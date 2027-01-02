from __future__ import annotations

from dataclasses import dataclass,replace
import math
import re

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import splu

EPS0=8.8541878128e-12
MU0=1.25663706212e-6


@dataclass(frozen=True)
class Layer:
    y_min_um:float
    y_max_um:float
    relative_permittivity:float


@dataclass(frozen=True)
class Conductor:
    name:str
    x_min_um:float
    x_max_um:float
    y_min_um:float
    y_max_um:float


@dataclass(frozen=True)
class CrossSection:
    width_um:float
    height_um:float
    grid_um:float
    layers:tuple[Layer,...]
    conductors:tuple[Conductor,...]
    resistivity_ohm_m:float=1.72e-8  # bulk copper; real wires this narrow are higher

    def validate(self)->None:
        if not all(math.isfinite(v) and v>0 for v in (self.width_um,self.height_um,self.grid_um)):
            raise ValueError("domain dimensions and grid must be finite and positive")
        if not math.isfinite(self.resistivity_ohm_m) or self.resistivity_ohm_m<0:
            raise ValueError("resistivity must be finite and nonnegative")
        for n,v in (("width",self.width_um),("height",self.height_um)):
            cells=v/self.grid_um
            if abs(cells-round(cells))>1e-9:
                raise ValueError(f"{n} must be an integer multiple of the grid")
        if not self.layers or not self.conductors:
            raise ValueError("at least one dielectric layer and signal conductor are required")
        ordered=sorted(self.layers,key=lambda layer:layer.y_min_um)
        if abs(ordered[0].y_min_um)>1e-9 or abs(ordered[-1].y_max_um-self.height_um)>1e-9:
            raise ValueError("dielectric layers must cover the full domain height")
        for i,layer in enumerate(ordered):
            if not all(math.isfinite(v) for v in (layer.y_min_um,layer.y_max_um,layer.relative_permittivity)):
                raise ValueError("layer parameters must be finite")
            if layer.relative_permittivity<1 or layer.y_min_um>=layer.y_max_um:
                raise ValueError("layers require er >= 1 and positive thickness")
            if i and abs(ordered[i-1].y_max_um-layer.y_min_um)>1e-9:
                raise ValueError("dielectric layers must be contiguous and non-overlapping")
            for edge in (layer.y_min_um,layer.y_max_um):
                if abs(edge/self.grid_um-round(edge/self.grid_um))>1e-9:
                    raise ValueError("dielectric interfaces must align to grid")
        names=[c.name for c in self.conductors]
        if len(names)!=len(set(names)) or any(not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", name) for name in names):
            raise ValueError("conductor names must be unique SPICE identifiers (letter followed by letters, digits, or underscores)")
        for c in self.conductors:
            vals=(c.x_min_um,c.x_max_um,c.y_min_um,c.y_max_um)
            if not all(math.isfinite(v) for v in vals):raise ValueError("conductor geometry must be finite")
            if not (0<=c.x_min_um<c.x_max_um<=self.width_um and 0<=c.y_min_um<c.y_max_um<=self.height_um):
                raise ValueError(f"conductor {c.name} lies outside the cross-section")
            for edge in vals:
                if abs(edge/self.grid_um-round(edge/self.grid_um))>1e-9:
                    raise ValueError("conductor edges must align to the FDM grid")
        for i,a in enumerate(self.conductors):
            for b in self.conductors[i+1:]:
                overlap_x=max(a.x_min_um,b.x_min_um)<min(a.x_max_um,b.x_max_um)
                overlap_y=max(a.y_min_um,b.y_min_um)<min(a.y_max_um,b.y_max_um)
                if overlap_x and overlap_y:raise ValueError("signal conductors must not overlap")


@dataclass(frozen=True)
class Extraction:
    names:tuple[str,...]
    capacitance_f_per_m:np.ndarray
    vacuum_capacitance_f_per_m:np.ndarray
    inductance_h_per_m:np.ndarray
    max_linear_residual:float
    grid_shape:tuple[int,int]
    resistance_ohm_per_m:np.ndarray|None=None


def _solve_basis(section:CrossSection,relative_override:float|None=None):
    """Capacitance matrix from one field solution per conductor.

    Nodes sit on the corners of square cells. Each cell has one permittivity,
    so a boundary between layers lies exactly on a row of nodes, and a link along
    it takes half of its width from each layer.
    """
    grid=section.grid_um
    nx,ny=round(section.width_um/grid)+1,round(section.height_um/grid)+1
    row=lambda y:round(y/grid)
    cell=np.ones((ny-1,nx-1))
    for layer in section.layers:
        cell[row(layer.y_min_um):row(layer.y_max_um),:]=(layer.relative_permittivity if relative_override is None
                                                         else relative_override)
    masks=[]
    boundary=np.zeros((ny,nx),dtype=bool);boundary[[0,-1],:]=True;boundary[:,[0,-1]]=True
    for c in section.conductors:
        mask=np.zeros((ny,nx),dtype=bool)
        mask[row(c.y_min_um):row(c.y_max_um)+1,row(c.x_min_um):row(c.x_max_um)+1]=True
        if np.any(mask&boundary):raise ValueError("signal conductor must not touch the grounded domain boundary")
        if any(np.any(mask&other) for other in masks):raise ValueError("signal conductors must not overlap or touch")
        masks.append(mask)
    across,up=np.zeros((ny,nx-1)),np.zeros((ny-1,nx))
    across[:-1]+=cell/2;across[1:]+=cell/2
    up[:,:-1]+=cell/2;up[:,1:]+=cell/2
    node=np.arange(nx*ny).reshape(ny,nx)
    a=np.concatenate((node[:,:-1].ravel(),node[:-1,:].ravel()))
    b=np.concatenate((node[:,1:].ravel(),node[1:,:].ravel()))
    link=EPS0*np.concatenate((across.ravel(),up.ravel()))
    matrix=coo_matrix((np.concatenate((link,link,-link,-link)),
                       (np.concatenate((a,b,a,b)),np.concatenate((a,b,b,a)))),shape=(nx*ny,nx*ny)).tocsr()
    held=np.logical_or.reduce([boundary,*masks]).ravel();free=~held
    voltage=np.array([mask.ravel() for mask in masks],dtype=float).T
    inner=matrix[free][:,free].tocsc();drive=-(matrix[free][:,held]@voltage[held])
    voltage[free]=splu(inner).solve(drive)
    residual=float(np.max(np.abs(inner@voltage[free]-drive)))
    charge=matrix@voltage  # charge at every node; only conductors and the ground box carry any
    capacitance=np.array([[charge[mask.ravel(),j].sum() for j in range(len(masks))] for mask in masks])
    return 0.5*(capacitance+capacitance.T),residual,(ny,nx)


def extract(section:CrossSection)->Extraction:
    section.validate()
    cap,residual,shape=_solve_basis(section)
    cap0,residual0,shape0=_solve_basis(section,relative_override=1.0)
    if shape!=shape0:raise ArithmeticError("vacuum and dielectric grid shapes differ")
    inductance=MU0*EPS0*np.linalg.inv(cap0)
    inductance=0.5*(inductance+inductance.T)
    if np.min(np.linalg.eigvalsh(cap))<=0 or np.min(np.linalg.eigvalsh(inductance))<=0:
        raise ArithmeticError("extracted matrix is not positive definite; refine or expand the cross-section")
    resistance=np.array([section.resistivity_ohm_m/((c.x_max_um-c.x_min_um)*(c.y_max_um-c.y_min_um)*1e-12)
                         for c in section.conductors])
    return Extraction(tuple(c.name for c in section.conductors),cap,cap0,inductance,
                      max(residual,residual0),shape,resistance)


def enlarged(section:CrossSection,factor:float)->CrossSection:
    """Same wires and ground plane below, with the grounded sides and top further away."""
    snap=lambda v:round(v/section.grid_um)*section.grid_um
    extra=snap(section.width_um*(factor-1)/2);height=snap(section.height_um*factor)
    ordered=sorted(section.layers,key=lambda layer:layer.y_min_um)
    return replace(section,width_um=section.width_um+2*extra,height_um=height,
                   layers=(*ordered[:-1],replace(ordered[-1],y_max_um=height)),
                   conductors=tuple(replace(c,x_min_um=c.x_min_um+extra,x_max_um=c.x_max_um+extra) for c in section.conductors))

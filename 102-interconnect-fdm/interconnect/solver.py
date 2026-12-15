from __future__ import annotations

from dataclasses import dataclass
import math
import re

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve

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

    def validate(self)->None:
        if not all(math.isfinite(v) and v>0 for v in (self.width_um,self.height_um,self.grid_um)):
            raise ValueError("domain dimensions and grid must be finite and positive")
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


def _grid_and_masks(section:CrossSection,relative_override:float|None=None):
    nx=round(section.width_um/section.grid_um)+1
    ny=round(section.height_um/section.grid_um)+1
    xs=np.linspace(0,section.width_um*1e-6,nx)
    ys=np.linspace(0,section.height_um*1e-6,ny)
    er=np.empty((ny,nx),dtype=float)
    for layer in section.layers:
        mask=(ys[:,None]>=layer.y_min_um*1e-6-1e-15)&(ys[:,None]<=layer.y_max_um*1e-6+1e-15)
        er[mask[:,0],:]=relative_override if relative_override is not None else layer.relative_permittivity
    dx=section.grid_um*1e-6;dy=dx
    boundary=np.zeros((ny,nx),dtype=bool);boundary[[0,-1],:]=True;boundary[:,[0,-1]]=True
    masks=[]
    for c in section.conductors:
        mask=((xs[None,:]>=c.x_min_um*1e-6-1e-15)&(xs[None,:]<=c.x_max_um*1e-6+1e-15)&
              (ys[:,None]>=c.y_min_um*1e-6-1e-15)&(ys[:,None]<=c.y_max_um*1e-6+1e-15))
        if np.any(mask&boundary):raise ValueError("signal conductor must not touch the grounded domain boundary")
        masks.append(mask)
    for i in range(len(masks)):
        for j in range(i+1,len(masks)):
            if np.any(masks[i]&masks[j]):raise ValueError("signal conductors must not overlap")
    return xs,ys,er,dx,dy,boundary,masks


def _solve_basis(section:CrossSection,relative_override:float|None=None):
    xs,ys,er,dx,dy,boundary,masks=_grid_and_masks(section,relative_override)
    conductor_union=np.logical_or.reduce(masks)
    free=~(boundary|conductor_union)
    index=np.full(free.shape,-1,dtype=int);index[free]=np.arange(np.count_nonzero(free))
    ny,nx=free.shape
    # Four-neighbor finite-volume Laplacian, with harmonic face-permittivity average.
    edge_data=[]
    for y in range(ny):
        for x in range(nx):
            if not free[y,x]:continue
            row=index[y,x];diag=0.0
            for yn,xn,spacing,face in ((y,x-1,dx,dy),(y,x+1,dx,dy),(y-1,x,dy,dx),(y+1,x,dy,dx)):
                if not (0<=yn<ny and 0<=xn<nx):continue
                er1,er2=er[y,x],er[yn,xn]
                ef=2*er1*er2/(er1+er2) if er1+er2 else 0.0
                conductance=EPS0*ef*face/spacing
                diag+=conductance
                if free[yn,xn]:
                    edge_data.append((row,int(index[yn,xn]),-conductance))
            edge_data.append((row,row,diag))
    rows=[item[0] for item in edge_data];cols=[item[1] for item in edge_data];data=[item[2] for item in edge_data]
    matrix=coo_matrix((data,(rows,cols)),shape=(np.count_nonzero(free),np.count_nonzero(free))).tocsr()
    solutions=[];residual=0.0
    for basis,mask in enumerate(masks):
        rhs=np.zeros(np.count_nonzero(free))
        # Rebuild conductor boundary RHS; compact enough for portfolio-sized grids.
        for y in range(ny):
            for x in range(nx):
                if not free[y,x]:continue
                row=index[y,x]
                for yn,xn,spacing,face in ((y,x-1,dx,dy),(y,x+1,dx,dy),(y-1,x,dy,dx),(y+1,x,dy,dx)):
                    if not (0<=yn<ny and 0<=xn<nx) or free[yn,xn] or boundary[yn,xn]:continue
                    if mask[yn,xn]:
                        er1,er2=er[y,x],er[yn,xn];ef=2*er1*er2/(er1+er2)
                        rhs[row]+=EPS0*ef*face/spacing
        values=spsolve(matrix,rhs)
        residual=max(residual,float(np.max(np.abs(matrix@values-rhs))))
        grid=np.zeros((ny,nx));grid[free]=values;grid[mask]=1.0
        solutions.append(grid)
    capacitance=np.zeros((len(masks),len(masks)))
    for i,mask in enumerate(masks):
        for j,voltage in enumerate(solutions):
            charge=0.0
            for y,x in zip(*np.nonzero(mask)):
                for yn,xn,spacing,face in ((y,x-1,dx,dy),(y,x+1,dx,dy),(y-1,x,dy,dx),(y+1,x,dy,dx)):
                    if not (0<=yn<ny and 0<=xn<nx) or mask[yn,xn]:continue
                    # This conductor is at 1 only for its own basis; otherwise zero.
                    v_cond=1.0 if i==j else 0.0
                    if boundary[yn,xn]:v_neighbor=0.0
                    else:v_neighbor=voltage[yn,xn]
                    er1,er2=er[y,x],er[yn,xn];ef=2*er1*er2/(er1+er2)
                    charge+=EPS0*ef*face/spacing*(v_cond-v_neighbor)
            capacitance[i,j]=charge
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
    return Extraction(tuple(c.name for c in section.conductors),cap,cap0,inductance,
                      max(residual,residual0),shape)

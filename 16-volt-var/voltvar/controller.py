"""Volt-VAR droop controller with deadband and inverter capability clipping."""
from dataclasses import dataclass


@dataclass(frozen=True)
class VoltVarConfig:
    v1_pu:float=.94
    v2_pu:float=.98
    v3_pu:float=1.02
    v4_pu:float=1.06
    q_max_kvar:float=300.

    def __post_init__(self):
        if not self.v1_pu<self.v2_pu<self.v3_pu<self.v4_pu:
            raise ValueError("Volt-VAR voltage breakpoints must be strictly increasing")
        if self.q_max_kvar<=0:raise ValueError("q_max_kvar must be positive")


def volt_var_q_kvar(voltage_pu:float,config=VoltVarConfig()):
    """Positive Q injects capacitive vars at low voltage; negative Q absorbs at high voltage."""
    c=config; q=c.q_max_kvar
    if voltage_pu<=c.v1_pu:return q
    if voltage_pu<c.v2_pu:return q*(c.v2_pu-voltage_pu)/(c.v2_pu-c.v1_pu)
    if voltage_pu<=c.v3_pu:return 0.
    if voltage_pu<c.v4_pu:return -q*(voltage_pu-c.v3_pu)/(c.v4_pu-c.v3_pu)
    return -q


def inverter_q_limit_kvar(p_kw,s_kva,q_request_kvar):
    """Clip vars to the circle P²+Q²<=S²; preserve real-power dispatch."""
    if s_kva<=0 or abs(p_kw)>s_kva:raise ValueError("invalid inverter operating point")
    import math
    q_limit=math.sqrt(max(0,s_kva*s_kva-p_kw*p_kw))
    return max(-q_limit,min(q_limit,q_request_kvar))

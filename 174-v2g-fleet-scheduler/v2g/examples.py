import numpy as np
from .model import Fleet

def synthetic_fleet(count=1000,horizon=24,seed=174):
    rng=np.random.default_rng(seed)
    cap=rng.uniform(50,75,count)
    arrival=rng.integers(0,max(1,horizon-8),count)
    duration=rng.integers(7,11,count)
    departure=np.minimum(horizon,arrival+duration)
    initial=rng.uniform(.25,.55,count)
    target=rng.uniform(.72,.84,count)
    return Fleet(cap,initial,target,arrival,departure,
                 np.full(count,7.2),np.full(count,5.0),np.full(count,48.0))

def synthetic_prices():
    # Positive illustrative day-ahead prices ($/kWh), with overnight lows and evening peaks.
    return np.array([.045,.042,.040,.038,.040,.050,.070,.085,.090,.082,.074,.068,
                     .064,.060,.058,.062,.075,.095,.120,.135,.110,.085,.065,.052])

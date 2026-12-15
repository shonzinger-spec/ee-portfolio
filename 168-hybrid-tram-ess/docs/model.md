# Model description

Positive power is traction demand and discharges storage; negative power is regenerative braking and charges storage. A first-order low-pass filter assigns the slower component to the battery and the remaining transient to the ultracapacitor. Each device is limited by charge/discharge power, SOC window, capacity and one-way efficiency. If the capacitor saturates, feasible residual power is reassigned to the battery. The battery-only comparator has the same battery limits and initial SOC.

Battery throughput is the sum of absolute terminal energy flow. The equivalent-full-cycle proxy is half of this two-way throughput divided by usable energy, so one charge/discharge pair counts as approximately one cycle. The reported cycle-throughput reduction compares this proxy with the battery-only case under the same synthetic duty cycle.

This is an energy-level model, not a cell electrochemical or thermal model. It omits voltage/current maps, DC/DC converter dynamics, pack topology, temperature, calendar aging, depth-of-discharge aging curves, route variation, auxiliary loads and measured vehicle data. It cannot establish service life or certified sizing.

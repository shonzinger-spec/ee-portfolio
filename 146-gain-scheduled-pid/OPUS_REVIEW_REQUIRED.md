# Review record

Status: **reviewed and corrected, 2 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The pump equations and the table of gains were correct. Problems corrected:

- **The adaptive controller cancelled its own first reaction.** At each change of the request it shifted its integral so that the larger error had no effect. That is why it did worse than a fixed controller. This step is gone.
- **The controllers asked for more than the pump can do.** They then hit the command limit and recovered slowly. All of them now follow a smooth target that stays within the pump's ability.
- **The time each change takes was not reported,** although the README asks for it. Settling time and overshoot are now given for every change.
- **The comparison left out the other side of the trade.** One fixed set of gains, tuned for the middle, was the only rival. Gains tuned for low and for high flow are now compared too, and so is how much sensor noise shakes the command.
- The derivative gain came from a rule of thumb. It now follows from the pump's two time constants.
- Changes in the wrong order and missing values were accepted.
- All ten planted faults passed the tests. The gate now catches twenty-one.

**What the comparison shows:** gains tuned for high flow settle faster than the adaptive ones, in about one second instead of two. The price is at low flow, where they pass on sensor noise more than four times as strongly. Gains tuned for low flow are calm, but overshoot three times as much at high flow. The adaptive controller settles after every change and avoids both extremes. It is not the fastest.

## Remaining limits

The pump is invented, and the controller knows its equations exactly. A real pump would differ from them. Delays, which limit how high gains may be, are not modeled.

# 64-QAM baseband modem

## In plain words

**How much noise pushes a symbol across a decision boundary?**

1. Group six random bits into two Gray-coded eight-level coordinates.
2. Upsample, shape both coordinates with a pulse, add complex noise and correlate at the receiver.
3. Decode both axes and compare recovered bits with the original stream. No errors appeared in the 30 dB sample. A longer run could still reveal rare errors.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#211)** · [Run data](../docs/data/211.json)

[![64-QAM baseband modem](../docs/motion/211.gif)](https://shonzinger.com/lab/#211)

## Reading the experiment

The horizontal axis is symbol. The plotted series are Transmitted I, Received I (level). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | bit error rate | evm percent |
| --- | ---: | ---: |
| 14 dB | 0.0800833 | 19.8921 |
| 22 dB | 0.00185417 | 7.95457 |
| 30 dB | 0 | 3.11446 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `np.allclose(tx@pulse,symbols) and ber<.15`

## Scope

Perfect symbol timing and carrier alignment isolate additive noise. This is an educational model for study 211.

# Integer convolution classifier

## In plain words

**Can a small processor distinguish rising from falling sensor readings using only integers?**

1. Learn a pair of output scores from short, noisy ramps.
2. Run two opposing edge filters and keep the strongest positive responses.
3. Compare the scores and leave a flat signal tied.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#113)** · [Run data](../docs/data/113.json)

[![Integer convolution classifier](../docs/motion/113.gif)](https://shonzinger.com/lab/#113)

## Method

The offline Python script fits a linear classifier on pooled features from synthetic 16-sample ramps. A margin update adjusts the weights whenever a training example scores too weakly. Two fixed three-tap filters measure opposite gradients. Both those filters and the trained head use symmetric signed bytes with a scale of 1/32. The build regenerates and compares the frozen header.

Inference runs entirely in C. Valid convolutions produce 14 values per filter. ReLU discards negative responses and pairwise max pooling leaves seven values per channel. The dense layer accumulates 14 products in 32 bits. Each dot product rounds the absolute sum before a five-bit shift, restores its sign and saturates to ±127.

## What the test shows

The two scores crossed at zero on a sweep from −7 to +7 counts per sample. All 200 noisy evaluation ramps had the expected sign. Their slope magnitudes were 3, 5 and 7, distinct from training at 2, 4 and 6. Separate checks exercise clipping and rounding near zero.

## Run it

From this directory, run `bash run.sh` with Python 3 and a C11 compiler installed. The script builds in a temporary directory, runs the checks and writes `trace.json`. Each scenario stores the horizontal coordinates followed by the two plotted series.

## Limits

This exercise uses synthetic ramps, fixed input length and a learned output layer. Scores are uncalibrated. A flat input carries no directional evidence. Host tests give no measurement of microcontroller power or inference time.

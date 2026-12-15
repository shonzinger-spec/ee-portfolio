# References

- Robert Bristow-Johnson, *Audio EQ Cookbook*, adapted by the W3C Audio Working Group as a Working Group Note: https://www.w3.org/TR/audio-eq-cookbook/ . The implementation uses its normalized peaking and low/high shelf biquad equations, with shelf slope S=1. See sections 2, especially the peaking EQ, low shelf, and high shelf coefficient definitions.

The reference provides floating-point equations. This project independently evaluates their parameterized forms in integer fixed-point arithmetic; it does not copy source code from the reference.

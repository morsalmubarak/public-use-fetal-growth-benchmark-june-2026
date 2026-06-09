# Hadlock EFW Formula Notes

The manuscript uses Hadlock estimated fetal-weight formulas as clinical comparators. The exact implementation should be checked against the cited BCA fetal-size source and the INTERGROWTH updated Hadlock EFW materials before analysis.

Commonly used Hadlock four-parameter form:

```text
log10(EFW) = 1.3596
             + 0.0064 * HC
             + 0.0424 * AC
             + 0.1740 * FL
             + 0.00061 * BPD * AC
             - 0.00386 * AC * FL
```

Commonly used Hadlock three-parameter form:

```text
log10(EFW) = 1.326
             + 0.0107 * HC
             + 0.0438 * AC
             + 0.158 * FL
             - 0.00326 * AC * FL
```

Units must match the source formula, typically centimeters for ultrasound biometry and grams for EFW. This note is a working formula registry, not a final citation source.

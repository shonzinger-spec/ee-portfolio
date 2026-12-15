# Prompt 120 acceptance checklist

- [x] Fixed binary image header parser with strict bounds and format checks.
- [x] SHA-256 payload digest verification and RSA-PSS/SHA-256 signature verification through OpenSSL EVP.
- [x] Address/entry bounds and anti-rollback version rejection before authorization.
- [x] Tests for valid image, payload tampering, signature tampering, rollback, bad region, and truncated image.
- [x] Signature-bypass mutant is caught.
- [ ] Independent Opus security review of parsing, canonical signed bytes, trust anchor, rollback policy, and verify-before-use sequence.
- [ ] Integrate a real target crypto provider, protected counter, and boot chain before hardware/security claims.

---
name: tsc-check
description: "Run TypeScript type-checking before reporting task completion. Catches compile errors early."
---

# TypeScript Type-Check

Run this **before** reporting any frontend code change as done. Prevents shipping TypeScript errors that break the build.

## When to use

- After editing any `.ts` or `.tsx` file in `src/`
- Before telling the user a frontend task is complete
- After resolving a TypeScript error to confirm the fix

## Steps

1. Run the type-check:
   ```bash
   npx tsc --noEmit --pretty 2>&1
   ```
   Working directory: project root (`D:\project\AIStudy`)

2. If **zero errors** → task is complete.

3. If **errors found** → read the error output, fix each error, re-run until clean.

4. Report the result: either "TypeScript check passed ✅" or list remaining errors.

## Notes

- Timeout: 60 seconds
- This does NOT build — it only checks types (`--noEmit`)
- Use `--pretty` for readable error output on Windows

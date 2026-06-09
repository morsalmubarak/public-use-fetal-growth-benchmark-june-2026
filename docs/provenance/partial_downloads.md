# Partial Direct Download Status

The direct-download package is implemented and the smaller static files have been downloaded.

The full NCHS ZIP download was started with resumable `.part` files but stopped because the CDC transfer rate was slow enough that completing all multi-hundred-MB files would take a long time in one interactive run.

Resume the large files with:

```bash
python3 scripts/download_public_data.py --include-large --jobs 4
```

Then verify with:

```bash
python3 scripts/check_public_data_package.py
```


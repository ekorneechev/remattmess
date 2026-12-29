# remattmess

Version: 0.7

```
usage: remattmess [-h] [-b] [-d] [-u] [-v] [FILE]

REMove ATTachments from MESSage

positional arguments:
  FILE           message (file .eml or .msg) for remove

options:
  -h, --help     show this help message and exit
  -b, --backup   save attachments to FILE.backup before clearing them
  -d, --debug    debug output
  -u, --update   update script
  -v, --version  show version
```

By default, remattmess clears attachments in place without a backup.
Use `--backup` to save each attachment first.

    remattmess --backup mail.eml

This creates `mail.eml.backup/` next to the message. Files are numbered in
message order, so two attachments named `report.pdf` become `001-report.pdf`
and `002-report.pdf`. Files with missing or overly long names get names
like `003-attachment`. Inline images are included. An attached email is
saved as one file.

If the backup directory already exists or any attachment cannot be saved,
the command exits with an error and leaves the message unchanged. Messages
without attachments are left alone and no directory is created.

When processing multiple files, skip backup directories so saved emails stay intact.

    find . -type d -name '*.backup' -prune -o -type f \( -name '*.eml' -o -name '*.msg' \) -exec remattmess --backup {} \;

For python2 (2.6 and above) use remattmess.py2 (usage: remattmess message)

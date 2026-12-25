# departd.app

The files of the website [departd.app](https://www.departd.app). Cloudflare Pages hosts it.

## How a change goes live

1. A change to `site/` is pushed to `main`.
2. GitHub checks the files.
3. The run waits. Nothing changes on the website until the owner clicks **Approve and deploy**.
4. GitHub publishes to Cloudflare, confirms Cloudflare took it as the production version, and compares the live pages with the files.

To go back to an older version, revert the change and approve the new run.

## Before pushing

- `python3 tools/check_site.py files`
- This repository is public: a change can be read here before it is approved.
- After changing `site/assets/site.css` or `site.js`, change the `?v=` number in all four pages. Browsers keep the old file for up to a day otherwise.

## Rights

All rights reserved. This is not open-source material. The Geist fonts in `site/assets/fonts` are licensed under the SIL Open Font License 1.1 (`FONT-LICENSE.txt`).

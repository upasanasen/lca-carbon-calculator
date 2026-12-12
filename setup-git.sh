#!/usr/bin/env bash
#
# Retired. This script used to delete .git and create a fresh repository.
# The project is already on GitHub, so running that would destroy local history.
# It is now a no-op.

echo "setup-git.sh is retired and did not change anything." >&2
echo "It used to run 'rm -rf .git'. Do not use it to deploy." >&2
echo "The repository is already on GitHub. See DEPLOY.md for Streamlit Community Cloud." >&2
exit 1

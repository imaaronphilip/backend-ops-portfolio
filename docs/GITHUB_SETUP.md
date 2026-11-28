# Put the projects on GitHub

Nothing has been uploaded to your GitHub account. The supplied files are ready to review and upload.

## Prepare the folder

1. Extract the ZIP. Open its `backend-ops-portfolio` folder.
2. Install Python 3.11+ if needed, then run `python verify.py` in that folder. On Windows, `py verify.py` may be the appropriate command.
3. Run one demo, read its code, and make a small improvement with a test. Keep an accurate note of your own changes.
4. Upload this project folder, not your resume, private contact details, local databases, or the separate application guide. The `.gitignore` excludes generated databases and demo folders.

## Upload using Git

Create an empty repository named `backend-ops-portfolio` in your GitHub account. Keep it private while you review it, or choose public if you are ready to share it with recruiters. For this existing-folder method, do not initialize the remote with an extra README or license. Copy the repository's HTTPS URL from GitHub.

Open a terminal inside `backend-ops-portfolio` and run:

```bash
git init
git add .
git commit -m "Add Python and SQL operations prototypes"
git branch -M main
```

Then run `git remote add origin` followed by the exact HTTPS repository URL you copied, and run:

```bash
git push -u origin main
```

Sign in using GitHub's supported authentication flow if prompted. If Git asks for your name/email for commits, configure the identity you want associated with your commits; GitHub provides a private noreply email option. No credentials belong in this repository.

If the remote already contains commits, clone it first and copy the project files into that clone. Do not force-push over existing work.

## After upload

Open the repository's Actions tab. The included workflow runs tests and demos on Python 3.11 and 3.12. It is configured here but has not been run on your GitHub account. Make sure it passes there before referring to CI as verified.

Add the real repository URL to your resume's contact line. Your uploaded resume had a LinkedIn label without a recoverable hyperlink and no GitHub URL, so neither was invented in the revised resume. A private repository will not be visible to recruiters without access.

You can keep all three projects in one repository. Each project's folder also works independently if you later split them into separate repositories; move or adapt the test workflow when doing so.

Official references, accessed 20 November 2026:

- [GitHub repository quickstart](https://docs.github.com/en/repositories/creating-and-managing-repositories/quickstart-for-repositories)
- [Building and testing Python with GitHub Actions](https://docs.github.com/en/actions/tutorials/build-and-test-code/python)

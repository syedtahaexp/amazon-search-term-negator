# Publishing to GitHub (maintainer notes)

The repo holds the **source** (`skill/amazon-search-term-negator/`). The **`.skill` file** is a
build of that folder and goes in **Releases**, not in the code (it is git-ignored).

## First upload

### Option A: GitHub website (no git needed)

1. github.com > **New repository** > name `amazon-search-term-negator` > Public or Private >
   **Create repository** (do not add a README; this repo has one).
2. On the empty repo page click **uploading an existing file**.
3. Unzip the repo zip on your computer, open the `amazon-search-term-negator` folder, select
   **everything inside it** and drag it onto the page. Commit.
4. Folders starting with a dot are often hidden by your computer and skipped by drag-and-drop.
   If `.github/workflows/release.yml` and `.gitignore` are missing after the upload:
   **Add file > Create new file**, type the path (e.g. `.github/workflows/release.yml`), paste
   the file's content, commit. Repeat for `.gitignore`.

### Option B: git command line

```bash
cd amazon-search-term-negator          # the unzipped repo folder
git init -b main
git add .
git commit -m "Amazon Search Term Negator v1.0.0"
git remote add origin https://github.com/<your-username>/amazon-search-term-negator.git
git push -u origin main
```

## Create a release

### Manually

1. Repo page > **Releases** > **Draft a new release**.
2. **Choose a tag** > type `v1.0.0` > **Create new tag**.
3. Title `v1.0.0`; paste the 1.0.0 section of `CHANGELOG.md` as the description.
4. Drag `amazon-search-term-negator.skill` into **Attach binaries**.
5. **Publish release**.

Build the file first with `./tools/build_skill.sh` (writes `dist/amazon-search-term-negator.skill`),
or use the copy you already have.

### Automatically (with the included workflow)

Once `.github/workflows/release.yml` is in the repo, pushing a version tag builds the `.skill`
and creates the release with the file attached:

```bash
git tag v1.0.0
git push origin v1.0.0
```

On the website: **Releases > Draft a new release**, create tag `v1.0.0`, publish; the workflow
then attaches the `.skill` within a minute (check the **Actions** tab). If both you and the
workflow upload a file with the same name, the workflow replaces yours.

## Releasing an update

1. Edit files under `skill/amazon-search-term-negator/`.
2. Add a section to `CHANGELOG.md` (e.g. `## 1.1.0`).
3. Commit, then tag `v1.1.0` and push the tag (or draft a release with that tag).

Keep the skill name `amazon-search-term-negator` unchanged so people who re-install get an
update rather than a second copy.

## Before making the repo public

- Never commit real reports, bulk files, account sheets or run folders. The `.gitignore` blocks
  the usual names, but check `git status` before each commit.
- The only spreadsheet in the skill is the fictional demo account in `assets/example/`.

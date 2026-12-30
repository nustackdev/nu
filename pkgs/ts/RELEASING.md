# Releasing nu-ui

One npm package ships from this workspace: `@nustackdev/nu-ui`. GitHub Actions publishes it on a tag, with [publish-nu-ui.yml](../../.github/workflows/publish-nu-ui.yml). nudle ships as a Python wheel and has its own workflow, `publish-nudle.yml`.

## One-time setup

npm lets the workflow in by trusted publishing, there is no token. On npmjs.com open `@nustackdev/nu-ui`, Settings, Trusted publishing, and add GitHub Actions with the repo `nustackdev/nu` and the workflow `publish-nu-ui.yml`.

npm has this page only for a package that exists. So the first version is published by hand:

```bash
npm publish --workspace @nustackdev/nu-ui --access public
```

## Steps

```bash
# 1. Bump the version, and the list on top of CHANGELOG.md
$EDITOR pkgs/ts/nu-ui/package.json
(cd pkgs/ts && npm install)     # the lock follows

# 2. Commit and push
git commit -am "Bump nu-ui to 0.1.1"
git push

# 3. Tag that commit and push the tag
git tag nu-ui@0.1.1
git push origin nu-ui@0.1.1
```

The workflow checks types, runs the tests, builds, checks that the tag matches `package.json`, and publishes. To try it without publishing, run it by hand from the Actions page.

If `nu-ui` needs a newer `@softstone/ui`, that one is published first, and the peer range here follows.

## What ships

Only `dist/`, built by `npm run build`, which `prepack` runs too:

- ES modules with types, one file out per file in
- `dist/styles.css`: the classes only nodes use. The build takes out every class softstone's css already has

## Versions

`0.x.y` while it is still taking shape. A patch for compatible fixes, a minor for the rest.

## When it fails

- **"tag nu-ui@X.Y.Z does not match"**: the tag and `package.json` disagree. Fix one and tag again
- **"Cannot publish over the previously published versions"**: the version is taken, bump it

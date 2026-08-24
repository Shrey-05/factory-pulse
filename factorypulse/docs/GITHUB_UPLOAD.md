# Publish to GitHub

## Option A — upload the folder with Git

From the repository root:

```bash
git init
git add .
git commit -m "Initial FactoryPulse release"
git branch -M main
git remote add origin https://github.com/<YOUR_USERNAME>/factorypulse.git
git push -u origin main
```

Replace `<YOUR_USERNAME>` with your GitHub username after creating an empty repository named
`factorypulse`.

## Option B — upload the ZIP

Extract `factorypulse-github-ready.zip`, create a new GitHub repository named `factorypulse`,
and upload the extracted files. GitHub Actions will automatically run the test workflow on
push.

## Suggested repository metadata

**Name**

`factorypulse`

**Description**

`Manufacturing operations planning engine for production capacity, NPI, factory readiness, supply-chain risk, quality, and launch actions.`

**Topics**

`manufacturing`, `operations`, `production-planning`, `capacity-planning`, `supply-chain`, `npi`, `factory-readiness`, `python`, `operations-research`, `analytics`

## Suggested first pinned artifacts

1. `README.md`
2. `output/ops_dashboard.html`
3. `docs/METHODOLOGY.md`
4. `factorypulse/planning.py`
5. `tests/test_factorypulse.py`

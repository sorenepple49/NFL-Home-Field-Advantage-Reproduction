# SSH Setup for Reproducing the NFL Home-Field Advantage Project

This guide explains how to install and configure SSH on **Windows PowerShell**, authenticate with GitHub, and obtain the [NFL Home-Field Advantage Reproduction](https://github.com/sorenepple49/NFL-Home-Field-Advantage-Reproduction) repository.

> **Scope:** SSH provides secure access to GitHub. It **does not** install R, RStan, Python packages, or datasets, and does not by itself reproduce M1–M5 model fits. See the repository's model scripts and dependency documentation for those requirements.

## 1. Confirm OpenSSH is installed

Open PowerShell and run:

```powershell
ssh -V
Get-WindowsCapability -Online | Where-Object Name -like 'OpenSSH.Client*'
```

If `ssh -V` returns a version, proceed. If OpenSSH Client is missing, start **PowerShell as Administrator** and run:

```powershell
Add-WindowsCapability -Online -Name OpenSSH.Client~~~~0.0.1.0
```

Then open a new PowerShell session and verify `ssh -V`.

## 2. Create a GitHub SSH key

Check whether you already have a key first:

```powershell
Get-ChildItem "$env:USERPROFILE\.ssh" -ErrorAction SilentlyContinue
```

Do **not** overwrite an existing private key. If `id_ed25519` already exists, you can use that public key or create a differently named key. To generate a new key at the default location:

```powershell
ssh-keygen -t ed25519 -C "YOUR_GITHUB_EMAIL@example.com"
```

Replace the example email with your GitHub account email. Press Enter to accept the default path **only if it does not overwrite an existing key**. Set a passphrase when prompted.

## 3. Add your public key to GitHub

Display your **public** key:

```powershell
Get-Content "$env:USERPROFILE\.ssh\id_ed25519.pub"
```

Copy the entire output and add it at https://github.com/settings/keys using **New SSH key** (Authentication Key). If you created a differently named key, display its matching `.pub` file instead.

**Never commit or share a private key** (such as `id_ed25519`) or its passphrase. Only a `.pub` file is intended for sharing with GitHub.

## 4. Test SSH authentication

```powershell
ssh -T git@github.com
```

On first connection, verify the displayed host fingerprint against GitHub's published fingerprints before accepting: https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/githubs-ssh-key-fingerprints

A successful test typically says `Hi USERNAME! You've successfully authenticated, but GitHub does not provide shell access.` A nonzero exit code with that message can be normal.

## 5. Clone the research repository using SSH

```powershell
git clone git@github.com:sorenepple49/NFL-Home-Field-Advantage-Reproduction.git
cd NFL-Home-Field-Advantage-Reproduction
```

If the repository is already present locally and you want to switch its remote from HTTPS to SSH:

```powershell
cd "C:\Users\Soren\NFL-Home-Field-Advantage-Reproduction"
git remote -v
git remote set-url origin git@github.com:sorenepple49/NFL-Home-Field-Advantage-Reproduction.git
git fetch origin
```

Changing the remote URL is optional. HTTPS also works for cloning and reproducibility.

## 6. Recreate published charts from existing CSV results

After installing the project's required Python environment and obtaining all input CSVs:

```powershell
python code/nfl_venue/publish_m5_index.py
python code/nfl_venue/build_historical_hfa.py
```

These commands regenerate published **M5 index and historical comparison charts** from existing exports. They **do not refit** the Bayesian models. If source CSVs are not tracked in GitHub, obtain them separately from the project maintainers.

To check whether the R scripts are available:

```powershell
Get-ChildItem code/nfl_venue -Filter '*.R'
Rscript --version
```

Model refitting requires compatible R, Stan/RStan toolchains, package versions, required data, and substantial computation. Consult the model runner before executing it or overwriting any results.

## Troubleshooting

| Problem | Check |
|---|---|
| `ssh` not recognized | Install OpenSSH Client, restart PowerShell, and run `ssh -V` |
| `Permission denied (publickey)` | Confirm `.pub` key is on GitHub, and the matching private key is accessible locally |
| `Repository not found` | Verify the SSH remote and that your GitHub account has access |
| Host identity warning | Compare the fingerprint with GitHub's official fingerprint list; do not accept an unexplained mismatch |
| Reproduction script reports missing files | Confirm required source CSVs and software dependencies are available |

## Reproducibility limitations

- Historical observed franchise/stadium comparisons cover **2004–2023**. They are descriptive scoring margins, **not** strength-adjusted M5 estimates.
- The published weather-matched **M5 model** was trained on **2004–2015**, validated on **2016–2017**, tested on **2018–2019**, and examined 2020 separately. It does not use 2021–2023 in its fitted weather-matched analysis.
- M5 venue estimates refer to **37 historical training-period venues**; their uncertainty intervals and model-choice sensitivity should be retained when interpreting rankings.
- Neutral-designated games are excluded from observed home-venue comparisons. Displaced/temporary home-game classifications may need additional verification.

## Official references

- [GitHub: Connecting to GitHub with SSH](https://docs.github.com/en/authentication/connecting-to-github-with-ssh)
- [GitHub: Generating a new SSH key and adding it to the ssh-agent](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/generating-a-new-ssh-key-and-adding-it-to-the-ssh-agent)
- [Microsoft: OpenSSH for Windows](https://learn.microsoft.com/en-us/windows-server/administration/openssh/openssh_install_firstuse)

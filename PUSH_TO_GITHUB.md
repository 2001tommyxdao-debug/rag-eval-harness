# Getting this onto GitHub

I can't push for you. Authenticating to your GitHub account means handling your credentials, and that's yours to do. But everything is written, tested, and ready. Here's the whole thing, start to finish.

Open Terminal on your Mac.

---

## 1. Go to the folder and reset git

The sandbox left some junk in `.git`. Blow it away and start clean, so the history is authored by you on your own machine.

```bash
cd ~/Desktop/"WORK AND CAREER INFO"/rag-eval-harness

rm -rf .git .pytest_cache __pycache__ */__pycache__

git init -b main
git add -A
git commit -m "Severity-tiered eval harness for multi-tenant RAG"
```

---

## 2. Confirm it actually runs before you publish it

Never push a portfolio repo you haven't run.

```bash
pip3 install -r requirements.txt

python3 -m evalharness examples/goldens.yaml
# expect: GATE PASS

python3 -m evalharness examples/goldens.yaml --unsafe
# expect: GATE FAIL - release blocked, 3 P0 leaks

python3 -m pytest tests/ -q
# expect: 4 passed
```

If all three do what they say, you're good.

---

## 3. Create the repo on GitHub

**Easiest path, in the browser:**

1. Go to https://github.com/new
2. Repository name: `rag-eval-harness`
3. Description: `A severity-tiered evaluation harness for multi-tenant RAG systems. Isolation leaks block the release; correctness is tested last.`
4. **Public**
5. **Do NOT** check "Add a README", "Add .gitignore", or "Choose a license". You already have all three, and checking those boxes creates a conflict you'll have to untangle.
6. Create repository.

---

## 4. Push

GitHub will show you the commands. They'll look like this (swap in your username):

```bash
git remote add origin https://github.com/YOUR_USERNAME/rag-eval-harness.git
git push -u origin main
```

If it asks for a password, GitHub doesn't accept account passwords over HTTPS anymore. You need a **personal access token**:

- https://github.com/settings/tokens → Generate new token (classic)
- Scope: check `repo`
- Copy the token and paste it when Terminal asks for your password

(Or install GitHub CLI and run `gh auth login`, which handles this for you.)

---

## 5. Turn on Actions

The repo ships with CI at `.github/workflows/evals.yml`. It runs the test suite, runs the gate, and then **proves the gate actually blocks** by asserting the naive system fails.

After the first push, go to the **Actions** tab and enable workflows if prompted. You want that green check on the repo page. It's the whole point: it shows the gate isn't decorative.

---

## 6. Pin it on your profile

- Go to your GitHub profile → **Customize your pins** → pin `rag-eval-harness`.
- Add the repo URL to the **Portfolio** field on Cresta's and Glean's applications. Both have one, and both are otherwise empty for most candidates.

---

## What to say about it

When someone asks what it is:

> "It's an eval harness for multi-tenant RAG. The design argument is that most people test whether the answer is right, which is the least interesting property. A system that gets the right answer by guessing is more dangerous than one that says it doesn't know, because someone will act on it. So correctness is tested last, and a tenant-isolation leak is a P0 that blocks the release outright. The demo includes a naive system that leaks, so you can watch the gate stop it."

That's the pitch. It's short, it's a real opinion, and it's defensible because you built the thing.

---

## One thing to be clear about

This repo is **yours**. It's a clean-room implementation of a methodology, using a fictional domain (Northwind Logistics), synthetic data, and no employer content of any kind. I scanned it and it's clean.

Your internal tool at work is a different thing and stays where it is. If anyone asks, the honest and accurate line is:

> "The methodology is mine and I can talk about it freely. The system I built at work, and the golden set behind it, are my employer's and stay internal."

You already wrote that distinction yourself. It's the right one.

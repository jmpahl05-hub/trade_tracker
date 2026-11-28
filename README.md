# IFVG Trade Journal (Streamlit)

Files: `app.py` (pages), `ui.py` (styling/tables/charts), `core.py` (scoring/stats), `storage.py` (CSV + GitHub sync),
`import_workbook.py` (one-time import), `data/` (trades.csv, backtests.csv, settings.json),
`static/screenshots/` (chart images, served at /app/static/screenshots/), `.streamlit/config.toml` (theme + static serving).

## Run locally
    pip install -r requirements.txt
    streamlit run app.py

## Deploy on Streamlit Community Cloud
1. Push this whole folder (including `data/`) to a GitHub repo.
2. share.streamlit.io -> New app -> pick the repo, main file `app.py`.
3. To make edits permanent, add Secrets (app -> Settings -> Secrets):

       [github]
       token  = "ghp_..."        # fine-grained token, Contents: read & write on this repo only
       repo   = "your-user/your-repo"
       branch = "main"
       folder = "data"

   Without this, edits live only until the app restarts (Cloud disk is not persistent).

## Re-import from Excel
    python import_workbook.py IFVG_Trade_Journal.xlsx   # overwrites data/

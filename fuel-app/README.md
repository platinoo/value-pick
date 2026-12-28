# Platino Fuel

Real UK petrol and diesel prices from the government's Fuel Finder service.

Runs on Vercel, in London (`lhr1`), because the Fuel Finder API only answers UK addresses.

Setup: import this repository in Vercel, set **Root Directory** to `fuel-app`, and add two
environment variables: `FUEL_CLIENT_ID` and `FUEL_CLIENT_SECRET`. Never put the keys in a file.

- `api/stations.js`: names, places and opening hours, refreshed about twice a day
- `api/prices.js`: prices, refreshed about every 30 minutes
- Answers are kept by Vercel's cache, so visitors don't each call the government service
- Test: `node test.js`

Fuel data: Crown copyright, Open Government Licence v3.0.

## Countries
UK prices come through the private helper in `api/`. France, Spain and Italy (`fuel/europe.py`) and Turkey (`fuel/turkey.py`) are
collected by the "Update fuel" job from official public sources and saved on the `fuel-data` branch. Turkey has no public price for
each station, so the app compares the prices the companies report for each city. Prices that are old or far from all the others are left out.

After changing a key in Vercel, a plain Redeploy is skipped because no code changed (see `ignoreCommand`). Push any small change in this folder to restart it.

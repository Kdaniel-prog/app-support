# Usual Plate: the packaged products in the app

The app Usual Plate contains the file `products.db`, an extract of [Open Food Facts](https://world.openfoodfacts.org) as of 31 December 2026.

- **Source:** © Open Food Facts contributors. The database is available under the [Open Database License (ODbL) 1.0](https://opendatacommons.org/licenses/odbl/1-0/), its contents under the [Database Contents License (DbCL) 1.0](https://opendatacommons.org/licenses/dbcl/1-0/).
- **Our extract is a derivative database and is under the same license, the ODbL 1.0.** You may copy, change and share it under that license. The rest of the app is not part of it: the other food values are in separate files and come from the US Department of Agriculture and the German Bundeslebensmittelschlüssel (BLS).
- **What we changed:** we kept products sold in Hungary, Germany, Austria, Spain, France, the United Kingdom and the United States that at least one person has scanned (in Hungary all), left out entries whose numbers cannot be right, tidied the names, and joined entries of the same product. We added no data of our own.
- **How to make it yourself:** the two scripts here do exactly that from the public export of Open Food Facts.
  1. `python -I fetch_products.py all.tsv.gz` reads the export and keeps the columns we need.
  2. `python -I build_products.py all.tsv.gz products.db` checks, joins and writes the file. It is an SQLite database, described at the top of the script.

The export changes every day, so a file made later will differ. Open an issue in this repository if you want the exact file of an app version.

The numbers are entered by volunteers and can be wrong. Mistakes can be corrected by anyone on the [Open Food Facts website](https://world.openfoodfacts.org).

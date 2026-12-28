# Baycart

A React and Django portfolio store for exploring retail data. All prices are whole Indian rupees. Test orders only. No delivery, real funds or real card data. The original HTML and jQuery project remains in E-CommerceWebsite-master.zip and in Git history. The React rebuild replaces its browser-only cart counter with a tab-local basket and database-backed checkout.

[Phone capture](preview-390.png) · [Desktop capture](preview-1440.png)

![Desktop shop](preview-1440.png)

## Start a private development store

Install Docker with Compose v2. Run from this branch in a fresh checkout. Keep the generated secrets for subsequent runs.

```sh
umask 077
test -e .env || printf 'SECRET_KEY=%s\nDB_PASSWORD=%s\n' "$(openssl rand -hex 48)" "$(openssl rand -hex 32)" > .env
docker compose up -d --build
docker compose logs -f web
```

After Gunicorn starts, stop following logs. For sample analysis only, before creating any users, run

```sh
docker compose exec web python manage.py catalog --samples
docker compose exec web python manage.py createsuperuser
```

Visit http://localhost:8000. Sign in with the staff account and choose Account → Insights. Sign out to try registration. Select an illustration for details, compare nearby prices in that department, or use + to build a bag. Enter only a made-up delivery address. The local simulation immediately creates a simulated order. Account → Order history reads it from MySQL. Stop with docker compose down. The records volume persists.

## Design and trust boundaries

```mermaid
erDiagram
    User ||--o{ Order : owns
    Order ||--|{ Line : contains
    Product ||--o{ Line : references
    Order {
      uuid token UK
      string session UK
      string status
      datetime created
      string address
    }
    Line {
      int price
      int qty
    }
    Product {
      string category
      int stock
      int price
    }
```

React → same-origin JSON endpoints in store/views.py → Django ORM → MySQL 8.4 InnoDB. Gunicorn and WhiteNoise serve the app and compiled assets. Search, category and price sort operate over the public catalog. The server validates 1–40 distinct items, 1–10 units each, locks products in primary key order, checks stock and snapshots prices in one transaction. The total is Σ(quantity × snapshot price). A unique UUID protects against duplicate submissions. A failed gateway call rolls back. Never fulfil a browser redirect.

Django password validators and PBKDF2 hashing, HttpOnly sessions, CSRF checks, staff authorization, per-owner order queries and ORM parameters protect mutations and reads. No cross-origin API access is configured. A separate Attempt table counts requests per hashed IP and action in five-minute windows. Login and signup allow 12 each, checkout 30. Place behind the supplied trusted proxy. Add edge abuse controls, monitoring, backup tests, retention limits for addresses and rate records, account recovery and privacy review before inviting real customers. The shop uses usernames and does not verify identities.

## Retail analysis

The catalog command generates seven departments × five families × four variants. OS emoji are illustrative placeholders. It preserves existing stock on restart. Optional local samples use seed 33, ten inactive users with unusable passwords and 85 fabricated orders dated relative to initialization. They do not consume stock. The coffee/tea association is planted. Never interpret simulated turnover as revenue.

The staff report defaults to confirmed Baycart orders with status `paid`. This release only offers test checkout. It cannot create that status and therefore starts with zero paid orders and insufficient real history. A future verified settlement service must write that status after validating payment. No live payment path is enabled. The report uses order creation time as its purchase-time proxy.

In local mode only, the Order source selector switches to one isolated test cohort at a time (sample, simulated or test-paid). PUBLIC=1 rejects all test cohorts. Every metric and model uses the selected cohort exclusively, with no fallback to samples, pending orders or expired orders. No user identities appear. See store/analytics.py and store/forecast.py.

- RFM uses days since last purchase, order count and lifetime rupees. Standardize columns, assign to the nearest of three centroids by squared Euclidean distance and recompute means for 40 iterations. Empty groups are omitted. Small or uniform histories may yield fewer groups.
- Count each product once per basket. For A → B report support nAB/N, confidence nAB/nA and lift confidence/(nB/N). Keep pairs occurring at least three times with lift above one and show the top five by count.
- Next-basket regression uses consecutive orders per customer within one cohort, skipping equal-time transitions. Previous spend, distinct lines, purchase number and weekday predict the next total. Sort by target time and reserve the last 20%, moving all boundary ties into the holdout. Fit scaling only on training rows. With seed 7 compute H = tanh(XW+b), prediction = Hv+c. Backpropagate the squared loss derivative 2(prediction−target)/N through v and (1−H²), updating all weights and biases at 0.02 for 600 steps. Fewer than 40 pairs or 30 training examples returns insufficient data. The sample run had 60 training pairs and 15 validation pairs, MAE ₹970 versus ₹866 for mean spend. This model underperformed. Customers overlap across splits and the dataset is tiny and synthetic.
- app.jsx recommends the three closest prices within a product category, excluding the current item. This works without tracking browsing histories.

## Historical benchmark · external UK retailer, GBP

[Chen, D. (2012). Online Retail II. UCI Machine Learning Repository](https://doi.org/10.24432/C5CG6D) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The [aggregate output](historical-results.json) is derived from this source. It is independent of Baycart, never added to sales, and never used to fit the store model. The offline script reads the original zip without extracting files. Customer keys are used only in memory to group invoices. Keep raw files outside the repository.

```sh
python -m pip install numpy openpyxl==3.1.5
curl -fL 'https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip' -o ../retail.zip
sha256sum ../retail.zip
python -m unittest historical_test
OPENBLAS_NUM_THREADS=1 python historical.py ../retail.zip
```

Archive SHA-256 was `572e36277c2390fbfde10664750731e0a86f55e33470d91919085f0408e67bfb`. Starting with 1,067,371 rows across both worksheets, we excluded 22,523 overlapping first-sheet rows dated from December 1, 2010 onward, then counted and excluded 19,165 cancellation lines (invoice prefix C), 234,568 lines missing keys and 70 nonpositive lines. Remaining 791,045 rows formed 36,969 invoices. Sum quantity × price by customer and invoice, count distinct stock codes, then evaluate the same next-order model above.

| First held-out target (workbook time) | Training pairs | Held-out pairs | ANN MAE | Training mean MAE |
| --- | ---: | ---: | ---: | ---: |
| 2011-09-06 11:58 | 24,728 | 6,182 | £370 | £405 |

Errors rounded to whole pounds. This is a rolling one-step evaluation for repeat buyers. Earlier observed holdout purchases can supply later input features, while weights and scaling stay frozen. Buyers can appear in both periods. Gross invoice amounts include positive adjustments, may include repeated lines within a sheet and do not net out returns. A single historical split against a simple baseline cannot establish performance for Baycart.

## Stripe test checkout and hosting

For optional [Stripe Checkout](https://docs.stripe.com/checkout/fulfillment), configure STRIPE_KEY (sk_test_ only) and STRIPE_WEBHOOK (endpoint signing secret) via a secret store. Subscribe /stripe to checkout.session.completed and checkout.session.expired in test mode. For localhost forward test events to http://localhost:8000/stripe with Stripe CLI. Recreate web after changing settings. Only use test payment methods.

The SDK verifies signatures on raw bodies. The endpoint checks test mode, stored session, token, currency, paid state and paise total before settlement. Row locks make repeated notifications safe. Cancellation leaves stock reserved until expiry. Refresh order history after the webhook. Monitor pending sessions and replay missed events through Stripe. Session creation currently holds database locks during the network request. Reconcile stuck reservations and add a background recovery job before scaling.

For an independent deployment use an existing Linux VM with Docker Compose, DNS and Caddy on the host. [Oracle Always Free](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) may work subject to eligibility and capacity. No resources have been provisioned. Confirm the entire VM and storage allocation is free before use.

1. Use a fresh database volume, fresh secrets and PUBLIC=1 with HOST set to the DNS hostname without scheme in .env. Never reuse local sample data. The startup command refuses sampled orders in public mode. Back up any existing database before migrations.
2. Run Compose as above without --samples. Set HOST in the Caddy service environment and install the supplied Caddyfile. Permit inbound web traffic only on 80/443. Keep Gunicorn bound to loopback and MySQL internal. The proxy must overwrite forwarded protocol and client IP. Check HTTPS, cookies and webhook delivery. Public checkout stays unavailable without test keys.
3. Run python manage.py check --deploy inside web. HSTS is scoped to this host. Evaluate subdomains and preload separately before extending it. Keep database logs and credentials private, including initial MySQL root setup logs.

## Verification

For native development install requirements.txt with Python 3.12 and run npm ci and npm run build with Node 22. Export SECRET_KEY, DB_HOST, DB_PORT, DB_NAME, DB_USER and DB_PASSWORD for a disposable MySQL-compatible database. Run python manage.py migrate, python manage.py catalog, python manage.py collectstatic --noinput and python manage.py runserver --noreload. Never use the development server publicly.

- python manage.py test uses a separate test database. Grant the test principal rights to create and drop only test_market in addition to access to the development database. Tests include a two-buyer race for one unit and a mocked Checkout session with signed event fixtures.
- For browser tests on a disposable local store without Stripe, install Playwright for Python and run playwright install chromium then python smoke.py. CHROME optionally selects a local binary. The script creates users and simulated orders and writes the preview images.
- Tested here with MariaDB 11.8.9, Django 5.2 and Chromium. Docker, Oracle MySQL 8.4, public HTTPS and external Stripe transactions still need deployment verification.

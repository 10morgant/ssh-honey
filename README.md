# SSH honeypot

## Generate sample data

Start the application once to create `honeypot.db`, then run:

```sh
python seed_data.py
```

This appends 500 synthetic sessions and their events over the last seven days.
The generated IP addresses are reserved for documentation. Existing records and
settings are not changed, but sample data is not distinguished from real
traffic in the dashboard. Use a separate database if that matters.

Use `--count 1000`, `--days 30`, `--seed 42`, or `--database /path/to/honeypot.db`
to customize generation. The database must already exist and have the
application's schema. Running the script again appends more data. Data older
than the configured retention period will be removed by the application.
Run `python seed_data.py --help` for all options.

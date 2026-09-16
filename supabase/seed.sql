-- Local / CI seed data. `supabase start` and `supabase db reset` run this after migrations.
-- Real environments load the full security master with scripts/seed_securities.py.

insert into public.securities (symbol, name, type, exchange, cik) values
  ('AAPL', 'Apple Inc.',                          'stock', 'Nasdaq', '0000320193'),
  ('MSFT', 'Microsoft Corporation',               'stock', 'Nasdaq', '0000789019'),
  ('NVDA', 'NVIDIA Corporation',                  'stock', 'Nasdaq', '0001045810'),
  ('AMZN', 'Amazon.com, Inc.',                    'stock', 'Nasdaq', '0001018724'),
  ('GOOGL','Alphabet Inc.',                       'stock', 'Nasdaq', '0001652044'),
  ('JNJ',  'Johnson & Johnson',                   'stock', 'NYSE',   '0000200406'),
  ('JPM',  'JPMorgan Chase & Co.',                'stock', 'NYSE',   '0000019617'),
  ('XOM',  'Exxon Mobil Corporation',             'stock', 'NYSE',   '0000034088'),
  ('KO',   'The Coca-Cola Company',               'stock', 'NYSE',   '0000021344'),
  ('O',    'Realty Income Corporation',           'reit',  'NYSE',   '0000726728'),
  ('VTI',  'Vanguard Total Stock Market ETF',     'etf',   'NYSE Arca', null),
  ('VOO',  'Vanguard S&P 500 ETF',                'etf',   'NYSE Arca', null),
  ('SCHD', 'Schwab U.S. Dividend Equity ETF',     'etf',   'NYSE Arca', null),
  ('VFIAX','Vanguard 500 Index Fund Admiral Shares','mutual_fund', null, null)
on conflict (symbol) do nothing;

---
title: Learn-as-you-read glossary
glossary_version: 2026-10-10
founder_approved: pending
---
<!--
PRD Story 11.2 "Learn as you read" (F24, F30). docs/CONTRACTS.md#glossary.

Curated, versioned content, written once and the same for every reader at a given experience level. Nothing here is
generated per reader and no AI runs when someone reads it. Every entry defines a term in general: it never says whether
a value is good or bad, never names a company's number, and never suggests an action (PRD 11.2 AC2, NFR1, FR20).

Format: one "## Term" heading per entry, then "- key: value" lines.
  id          stable id (lower_snake_case), used by the web app
  aliases     comma-separated phrases marked in the brief. An alias with a capital letter matches only that exact
              case (EPS, Fed, 10-K); an all-lowercase alias also matches with a capital first letter, never in ALL CAPS
              (so "beta" never marks the ticker BETA). A trailing "s" is matched too.
  figures     (optional) stock-card figure ids this entry explains (apps/web/src/lib/figures.ts)
  kb          (optional) the matching knowledge-base note in corpus/ (file name without .md)
  source      one or more URLs from the FR35 sources (Investor.gov, FINRA, SEC, the Fed, BLS), comma-separated
  ask         (optional) the question "Ask in chat" types into the chat box; default "What does <term> mean?"
  beginner, intermediate, advanced: the explanations, at most 60 words each

After editing: bump glossary_version, run `python -m chat.kb.glossary --write` (from services/chat) to regenerate
apps/web/src/lib/glossary-data.json, and run the tests (they check every entry against the advice-policy word lists).
The founder approves each version (founder_approved: yes); until then GLOSSARY_ENABLED shows nothing, and only the
founder preview (GLOSSARY_FOUNDER_PREVIEW) shows the pending text. Any wording change resets it to pending.
-->

## P/E ratio
- id: pe
- aliases: P/E, P/E ratio, price-to-earnings ratio, price-to-earnings, PE ratio, price/earnings ratio
- figures: pe
- kb: price-to-earnings-ratio
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: Price-to-earnings ratio. It compares a share's price with how much profit the company made for each share over the past year. If a share costs $50 and the company earned $2.50 per share, the P/E is 20.
- intermediate: The share price divided by earnings per share (EPS), usually over the last 12 months ("trailing"). It shows how many dollars the market is paying for each dollar of annual profit. It is undefined when earnings are zero or negative.
- advanced: Price over trailing-twelve-month diluted EPS (or market cap over net income). Comparisons depend on the earnings basis (GAAP or adjusted), one-time items, the share count used, the industry and the level of interest rates. Forward P/E uses estimated earnings instead.

## Forward P/E
- id: forward_pe
- aliases: forward P/E, forward price-to-earnings, forward earnings multiple
- figures: forward_pe
- kb: price-to-earnings-ratio
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: Like the P/E ratio, but it uses the profit analysts expect the company to make over the next year instead of the profit it already made.
- intermediate: The share price divided by analysts' consensus estimate of earnings per share for the next 12 months or the next fiscal year. Because it rests on estimates, it changes when the estimates change.
- advanced: Price over consensus forward EPS (next twelve months or next fiscal year, depending on the data provider). Estimates are usually on an adjusted basis, so it is not directly comparable with a trailing GAAP P/E, and dispersion among analysts' estimates is not shown in the single figure.

## EPS (earnings per share)
- id: eps
- aliases: EPS, earnings per share, diluted EPS, adjusted EPS
- figures: eps
- kb: earnings-reports-and-eps
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: Earnings per share: the company's profit divided by the number of its shares. It shows how much profit belongs to each single share.
- intermediate: Net income (minus any preferred dividends) divided by the average number of shares outstanding for the period. Companies report it every quarter; "diluted" EPS counts shares that options and convertible securities could add.
- advanced: GAAP diluted EPS uses the treasury-stock and if-converted methods for potential shares. "Adjusted" or non-GAAP EPS excludes items management treats as unusual, and definitions differ by company. Buybacks change EPS through the share count even when net income is flat.

## Revenue
- id: revenue
- aliases: revenue, revenues, sales, net sales, top line
- figures: revenue
- kb: earnings-reports-and-eps
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: The total money a company takes in from selling its products or services, before any costs are taken out.
- intermediate: Total income from a company's main business over a period, before expenses. Often called the "top line" because it is the first line of the income statement. Net sales is revenue after returns and discounts.
- advanced: Recognized under ASC 606 when control of goods or services passes to the customer, which can differ from when cash is received. Figures depend on the period (quarter, year, trailing twelve months), and growth can be organic or come from acquisitions or currency changes.

## Market cap
- id: market_cap
- aliases: market cap, market capitalization
- figures: market_cap
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: Market capitalization: the total value of all of a company's shares. It is the share price times the number of shares.
- intermediate: Share price multiplied by shares outstanding. It is often used to group companies by size, such as large-cap, mid-cap and small-cap, and it changes every time the share price changes.
- advanced: Equity value only: it excludes debt and cash, which enterprise value adds and subtracts. Index providers often use float-adjusted market cap, which counts only shares available to the public, and size bands are set by convention rather than by rule.

## Beta
- id: beta
- aliases: beta
- figures: beta
- kb: market-volatility-and-drawdowns
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: A number that shows how much a stock's price has tended to move compared with the whole market. A beta of 1 means it has moved about as much as the market.
- intermediate: A measure of how a stock's returns have moved relative to a benchmark index, usually the S&P 500. Above 1, it has moved more than the index; below 1, less; a negative beta means it has tended to move the other way.
- advanced: The slope from regressing a stock's returns on the market's returns, usually over 2 to 5 years of weekly or monthly data. It describes past co-movement only, varies with the period and index chosen, and does not capture company-specific volatility.

## Dividend yield
- id: dividend_yield
- aliases: dividend yield
- figures: dividend_yield
- kb: dividends-and-ex-dividend-dates
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: The yearly dividends a company pays per share, shown as a percentage of the share price. A $2 yearly dividend on a $50 share is a 4% dividend yield.
- intermediate: Annual dividends per share divided by the current share price. Data providers may use the last 12 months of payments or the latest declared payment multiplied to a full year, so figures can differ.
- advanced: A ratio of dividends to price, so it moves with the share price as well as with the payout. Trailing and indicated (forward) yields can differ, and special one-time dividends can distort the trailing figure.

## Profit margin
- id: net_margin
- aliases: profit margin, net margin, net profit margin
- figures: net_margin
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: The share of each dollar of sales that is left as profit after all costs. A 10% profit margin means 10 cents of profit for every dollar of sales.
- intermediate: Net income divided by revenue, as a percentage, usually over the last 12 months. It counts every cost: production, operating expenses, interest and taxes.
- advanced: Net income over revenue. One-time gains, write-downs, tax items and interest costs can move it, so analysts often compare it with gross and operating margins. Typical levels differ widely between industries.

## Revenue growth
- id: revenue_growth
- aliases: revenue growth, sales growth
- figures: revenue_growth
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: How much a company's sales changed compared with an earlier period, shown as a percentage.
- intermediate: The percentage change in revenue from one period to the same period before, for example the last 12 months compared with the 12 months before, or a quarter compared with the same quarter a year earlier.
- advanced: Year-over-year comparisons remove most seasonality. Reported growth mixes organic growth with acquisitions, divestitures and currency effects, which companies often break out separately as "organic" or "constant currency" growth.

## EPS growth
- id: eps_growth
- aliases: EPS growth, earnings growth
- figures: eps_growth
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: How much a company's profit per share changed compared with an earlier period, shown as a percentage.
- intermediate: The percentage change in earnings per share over a period, often the last 12 months against the 12 months before. It reflects both changes in profit and changes in the number of shares.
- advanced: EPS growth can differ from net income growth because of buybacks or share issuance. It is not meaningful when the earlier figure is near zero or negative, and GAAP and adjusted bases can give very different growth rates.

## Debt-to-equity ratio
- id: debt_to_equity
- aliases: debt-to-equity, debt-to-equity ratio, debt to equity, D/E
- figures: debt_to_equity
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: Compares how much a company has borrowed with how much of the company belongs to its shareholders. A ratio of 1 means equal amounts of each.
- intermediate: Total debt divided by shareholders' equity, from the latest balance sheet. It is one measure of leverage: how much of the business is financed by borrowing rather than by owners.
- advanced: Definitions vary: some include leases or all liabilities. Buybacks and accumulated losses shrink book equity and can make the ratio very large or negative. Typical levels differ by industry and business model.

## Trading volume
- id: volume
- aliases: trading volume, volume, average volume, average daily volume
- figures: avg_volume, volume_vs_avg
- source: https://www.investor.gov/introduction-investing/investing-basics/how-stock-markets-work
- beginner: The number of shares that changed hands during a day. The average volume is the usual number of shares traded per day.
- intermediate: The count of shares traded in a period, usually one day. Comparing a day's volume with its recent average shows whether trading was heavier or lighter than usual; news, index changes and option expirations often lift it.
- advanced: Consolidated volume includes trades on every exchange and off-exchange venue. Averages are commonly taken over 10, 30 or 90 trading days, and turnover (volume divided by shares outstanding) allows comparison across companies of different sizes.

## Moving average
- id: moving_average
- aliases: moving average, 50-day average, 200-day average, 50-day moving average, 200-day moving average
- figures: sma_50, sma_200
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: The average closing price over a set number of recent trading days, such as the last 50 or 200 days. Each day the oldest price drops out and the newest is added.
- intermediate: A simple moving average adds up the closing prices for the last N trading days and divides by N. The 50-day and 200-day versions are common ways to smooth out daily price changes.
- advanced: A simple moving average weights each day equally; an exponential one weights recent days more. Both lag the price by construction, are sensitive to the window length, and describe past prices only.

## RSI (relative strength index)
- id: rsi
- aliases: RSI, relative strength index
- figures: rsi
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: A number from 0 to 100 that measures how fast and how much a price has moved over the last 14 trading days.
- intermediate: The relative strength index compares the size of recent up days with recent down days over a window, usually 14 days, and scales the result from 0 to 100. Higher values mean up days were larger than down days in that window.
- advanced: RSI = 100 − 100 / (1 + RS), where RS is the ratio of average gains to average losses over the window, typically with Wilder's smoothing. It is a descriptive momentum measure of past prices; it says nothing about the company's business.

## 52-week high and low
- id: range_52w
- ask: What is a 52-week high and low?
- aliases: 52-week high, 52-week low, 52-week range
- figures: range_52w
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: The highest and lowest prices a stock traded at over the past year.
- intermediate: The top and bottom trading prices over the last 52 weeks. Where the latest price sits in that range shows how it compares with the past year's prices.
- advanced: Usually based on intraday highs and lows rather than closing prices, so providers can differ slightly. The range is adjusted for stock splits but not for dividends.

## Closing price
- id: closing_price
- aliases: closing price, previous close, prior close
- figures: price
- source: https://www.investor.gov/introduction-investing/investing-basics/how-stock-markets-work
- beginner: The last price a stock traded at when the market closed for the day. A day's price change is usually measured from the day before's closing price.
- intermediate: The official price at the end of regular trading (4:00 p.m. Eastern for US stocks), set in a closing auction on the listing exchange. Daily price changes and many statistics are measured from it.
- advanced: The official close comes from the listing exchange's closing auction. Pre-market and after-hours trades don't change it, and historical series are adjusted for splits and, in "adjusted close" series, for dividends.

## Dividend
- id: dividend
- aliases: dividend, quarterly dividend, special dividend
- kb: dividends-and-ex-dividend-dates
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: A payment a company makes to its shareholders, usually in cash and often every three months. Companies don't have to pay dividends and can change them.
- intermediate: A distribution of part of a company's profits to shareholders, declared by the board of directors with a record date and a payment date. Regular dividends are usually quarterly; a special dividend is a one-time payment.
- advanced: Declared per share by the board, which can raise, cut or suspend it. The payout ratio compares dividends with earnings or free cash flow. Qualified and ordinary dividends are taxed differently in US taxable accounts.

## Ex-dividend date
- id: ex_dividend
- aliases: ex-dividend date, ex-dividend, ex-date
- kb: dividends-and-ex-dividend-dates
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: The cut-off day for the next dividend. Shares bought on or after this date don't come with the upcoming payment; the person who owned them before it gets it.
- intermediate: The first trading day on which a share trades without its next declared dividend. With US settlement one business day after a trade, the ex-dividend date is usually the same day as the record date.
- advanced: Set by the exchange from the board's record date. On the ex-date the opening reference price is typically reduced by about the dividend amount. Large special dividends can have different ex-date rules set by the exchange.

## Earnings
- id: earnings
- aliases: earnings, net income, net profit
- kb: earnings-reports-and-eps
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: A company's profit: what is left of its sales after all its costs, interest and taxes are paid.
- intermediate: Net income for a period, the "bottom line" of the income statement: revenue minus cost of goods, operating expenses, interest and taxes. Public companies report it every quarter.
- advanced: GAAP net income includes non-cash and one-time items such as impairments, gains on sales and tax adjustments, which is why many companies also report adjusted figures. Earnings and cash flow can differ because of accruals and timing.

## Earnings report
- id: earnings_report
- aliases: earnings report, earnings release, quarterly results, quarterly report card
- kb: earnings-reports-and-eps
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: A company's update on how it did over the last three months: its sales, its profit and often what it expects next.
- intermediate: A press release, usually furnished to the SEC on Form 8-K, with quarterly revenue, earnings, EPS and often guidance. The formal 10-Q or 10-K with full financial statements follows within weeks.
- advanced: The release is often unaudited and highlights management's chosen metrics, including non-GAAP measures that must be reconciled to GAAP. Reported figures are commonly compared with consensus estimates, and the full statements arrive in the 10-Q or 10-K.

## Guidance
- id: guidance
- aliases: guidance, financial guidance, outlook range
- kb: earnings-reports-and-eps
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: A company's own forecast of how it expects to do, such as the sales or profit it expects next quarter or next year.
- intermediate: Management's published expectations for future results, often a range for revenue, EPS or margins. Companies can raise, lower or withdraw guidance, and some don't give it at all.
- advanced: Forward-looking statements covered by safe-harbor language, so they carry no promise. Comparisons are usually made against the midpoint of the range and against consensus estimates; the basis (GAAP or adjusted) and the assumptions behind it vary by company.

## Consensus estimate
- id: consensus
- aliases: consensus estimate, consensus estimates, analyst estimates, analysts' estimates, Wall Street estimates
- kb: earnings-reports-and-eps
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: The average of what the analysts who follow a company expect it to report, for example its profit per share next quarter.
- intermediate: The mean or median of analysts' published forecasts for a figure such as revenue or EPS, compiled by data providers. Reported results are often described as above ("beat") or below ("miss") this number.
- advanced: Compiled by providers such as FactSet, LSEG or Visible Alpha, which differ in the analysts included and how stale estimates are handled. Estimates are usually on an adjusted basis, and the spread among them is not visible in the single figure.

## Earnings call
- id: earnings_call
- aliases: earnings call, conference call
- kb: earnings-reports-and-eps
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: A call, open to the public online, where a company's leaders talk about its latest results and answer analysts' questions.
- intermediate: A conference call held soon after an earnings release, in which executives discuss results and guidance and take questions from analysts. Many companies post a recording and transcript afterward.
- advanced: Prepared remarks plus a question-and-answer session, covered by forward-looking-statement disclaimers. Material information disclosed on the call falls under Regulation FD, which requires public rather than selective disclosure.

## Gross margin
- id: gross_margin
- aliases: gross margin, gross profit margin, gross profit
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: The share of sales left after paying the direct cost of making the products or delivering the services, before other costs like rent, salaries for office staff or research.
- intermediate: Revenue minus cost of goods sold, divided by revenue. It shows how much of each sales dollar remains to cover operating expenses, interest and taxes.
- advanced: Sensitive to what a company includes in cost of revenue (for example depreciation, freight or hosting), so comparisons across companies need care. Changes often reflect pricing, input costs, product mix and capacity use.

## Operating margin
- id: operating_margin
- aliases: operating margin, operating income, operating profit
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: The share of sales left after paying for running the business, before interest and taxes.
- intermediate: Operating income (revenue minus cost of goods sold and operating expenses) divided by revenue. It reflects the core business before financing costs and taxes.
- advanced: Excludes interest and taxes but includes depreciation, amortization and, under GAAP, items such as restructuring charges and impairments. Adjusted operating margins remove some of these, so definitions vary by company.

## Free cash flow
- id: free_cash_flow
- aliases: free cash flow, FCF
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: The cash a company has left from its business after paying for the buildings, equipment and other long-term things it needs.
- intermediate: Cash from operations minus capital expenditures. It shows cash available for paying debt, dividends, buybacks or acquisitions, and can differ from net income because of timing and non-cash items.
- advanced: Not a GAAP measure, so definitions vary: some subtract stock-based compensation, lease payments or acquisitions, others don't. Working-capital swings can move it a lot from quarter to quarter.

## EBITDA
- id: ebitda
- aliases: EBITDA, adjusted EBITDA
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: A measure of profit before interest, taxes and some accounting costs for wear and tear on equipment are taken out.
- intermediate: Earnings before interest, taxes, depreciation and amortization. It is often used to compare operating results across companies with different debt levels, tax situations and asset bases.
- advanced: A non-GAAP measure that ignores capital spending, working capital and stock-based compensation, so it can be much larger than cash flow. "Adjusted EBITDA" removes further items chosen by management; filings must reconcile it to net income.

## GAAP and non-GAAP
- id: gaap
- ask: What do GAAP and non-GAAP mean?
- aliases: GAAP, non-GAAP, adjusted earnings
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: GAAP is the standard set of accounting rules US public companies follow. "Non-GAAP" or "adjusted" numbers are versions the company calculates its own way, usually leaving some costs out.
- intermediate: Generally Accepted Accounting Principles are the US accounting rules set by the FASB. Non-GAAP measures, such as adjusted EPS, exclude items management considers unusual; SEC rules require them to be reconciled to the nearest GAAP figure.
- advanced: Regulation G and Item 10(e) of Regulation S-K govern non-GAAP disclosure: equal prominence for GAAP figures and a reconciliation. Common exclusions are stock-based compensation, amortization of acquired intangibles, restructuring and litigation costs; exclusions vary across companies and over time.

## Share buyback
- id: buyback
- aliases: buyback, share buyback, stock buyback, share repurchase, repurchase program
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: When a company uses its own money to purchase its shares back from the market, so fewer shares are left in public hands.
- intermediate: A company repurchasing its own stock, usually under a board-approved program with a dollar limit. It reduces shares outstanding, which raises EPS for the same net income. An authorization doesn't oblige the company to repurchase anything.
- advanced: Executed through open-market purchases, tender offers or accelerated share repurchase agreements. Repurchased shares are held as treasury stock or retired, and a 1% US excise tax applies to net repurchases. Programs can be paused or ended at any time.

## Stock split
- id: stock_split
- aliases: stock split, reverse split, reverse stock split
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: When a company divides each share into several smaller ones. In a 2-for-1 split, one $100 share becomes two $50 shares; the total value stays the same.
- intermediate: A change in the number of shares that leaves the company's total value unchanged. A forward split lowers the price per share; a reverse split combines shares and raises the price per share.
- advanced: Splits change the share count and per-share figures but not market cap or ownership percentages. Historical prices and per-share data are adjusted. Reverse splits are sometimes used to meet an exchange's minimum price rule.

## IPO
- id: ipo
- aliases: IPO, initial public offering
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: An initial public offering: the first time a company offers its shares to the public on a stock exchange.
- intermediate: The process by which a private company first issues shares to public investors, registered with the SEC through a prospectus (Form S-1). Underwriters set the offering price, and trading begins on an exchange.
- advanced: Registration on Form S-1 (F-1 for foreign issuers), a quiet period, a roadshow, book-building and pricing by underwriters, often with a lock-up keeping insiders from disposing of shares for months. Direct listings and SPAC mergers are alternative routes to a listing.

## Merger and acquisition
- id: merger
- ask: What is a merger or an acquisition?
- aliases: merger, acquisition, M&A, takeover
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: When one company takes over another (an acquisition) or two companies combine into one (a merger).
- intermediate: Deals in which companies combine or one acquires another, paid for with cash, shares or both. Large deals usually need approval from shareholders and regulators, and they can take months to close or be called off.
- advanced: Structures include stock-for-stock mergers, cash tender offers and asset purchases. US deals above size thresholds face Hart-Scott-Rodino antitrust review, and filings such as an 8-K, a merger proxy or Form S-4 describe the terms and conditions.

## Shares outstanding
- id: shares_outstanding
- ask: What are shares outstanding?
- aliases: shares outstanding, share count, outstanding shares
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: The total number of a company's shares that are owned by investors, including company insiders.
- intermediate: All shares a company has issued, minus shares it has repurchased and holds as treasury stock. It is used to calculate market cap and per-share figures such as EPS.
- advanced: Basic counts exclude options, warrants and convertibles; diluted counts include them under GAAP methods. The float excludes shares held by insiders and other restricted holders, and buybacks and issuance change the count over time.

## Dilution
- id: dilution
- aliases: dilution, dilutive, share dilution
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: When a company creates new shares, each existing share becomes a smaller slice of the company.
- intermediate: The reduction in existing shareholders' ownership percentage, and in per-share figures like EPS, when a company issues new shares, for example to raise money, pay employees or pay for an acquisition.
- advanced: Sources include secondary offerings, stock-based compensation, warrants and convertible securities. Diluted EPS shows the potential effect, and "accretive" or "dilutive" describes a deal's effect on per-share earnings.

## Balance sheet
- id: balance_sheet
- aliases: balance sheet
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: A snapshot of what a company owns, what it owes and what is left for its shareholders on a given day.
- intermediate: A financial statement listing assets, liabilities and shareholders' equity at a point in time. Assets always equal liabilities plus equity. It appears in every 10-Q and 10-K.
- advanced: Most assets are carried at historical cost less depreciation, some at current market value, and many intangibles built internally are not recorded at all. Off-balance-sheet commitments are described in the notes, which matter as much as the statement itself.

## Income statement
- id: income_statement
- aliases: income statement, profit and loss statement, P&L
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: The report that shows a company's sales, its costs and the profit or loss left over during a period such as a quarter.
- intermediate: A financial statement that starts with revenue, subtracts costs and expenses, and ends with net income and EPS for a period. It appears in every 10-Q and 10-K.
- advanced: Prepared on an accrual basis, so revenue and expenses are recorded when earned or incurred rather than when cash moves. Lines such as other income, discontinued operations and tax provisions can make net income differ from the core business's results.

## Write-down
- id: write_down
- aliases: write-down, writedown, impairment, impairment charge
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: When a company lowers the value of something it owns on its books because it is now worth less than recorded. It shows up as a cost.
- intermediate: A reduction in the recorded value of an asset, such as goodwill, inventory or equipment, when its value has fallen below its book value. It reduces reported profit but usually involves no cash payment at the time.
- advanced: Under GAAP, goodwill is tested for impairment at least yearly, and long-lived assets when events point to a loss of value. Impairments are non-cash and are often excluded from adjusted earnings; they can't be reversed for most assets under US GAAP.

## 10-K
- id: form_10k
- aliases: 10-K, Form 10-K, annual report
- source: https://www.sec.gov/edgar/search/
- beginner: A company's yearly report to the SEC. It describes the business, its risks and its full-year financial results.
- intermediate: The annual report US public companies file with the SEC, with audited financial statements, a business description, risk factors, legal proceedings and Management's Discussion and Analysis (MD&A). It is due 60 to 90 days after the fiscal year ends, depending on company size.
- advanced: Required by the Securities Exchange Act; certified by the CEO and CFO under Sarbanes-Oxley, with the auditor's opinion and, for larger filers, an internal-control report. Comparing the risk factors and MD&A with the prior year's 10-K shows what the company changed.

## 10-Q
- id: form_10q
- aliases: 10-Q, Form 10-Q, quarterly report
- source: https://www.sec.gov/edgar/search/
- beginner: A company's report to the SEC after each of the first three quarters of its year, with its latest financial results.
- intermediate: The quarterly report US public companies file for the first three fiscal quarters, with unaudited financial statements, MD&A and updates to risk factors and legal proceedings. It is due 40 to 45 days after the quarter ends.
- advanced: Financial statements are reviewed, not audited, by the auditor. Risk-factor updates need cover only material changes since the 10-K, so a 10-Q often refers back to the annual report instead of repeating it.

## 8-K
- id: form_8k
- aliases: 8-K, Form 8-K, current report
- kb: reading-an-8-k
- source: https://www.sec.gov/edgar/search/
- beginner: A short report a company files with the SEC to announce an important event, such as a new leader, a big deal or its quarterly results.
- intermediate: A "current report" US public companies file to disclose major events between their 10-Qs and 10-Ks, usually within four business days. Each event has a numbered item, such as 2.02 for results or 5.02 for leadership changes.
- advanced: Items cover events such as material agreements (1.01), acquisitions (2.01), results (2.02), impairments (2.06), leadership changes (5.02) and Regulation FD disclosures (7.01). Items 2.02 and 7.01 are "furnished" rather than "filed", which affects liability.

## SEC
- id: sec
- aliases: SEC, Securities and Exchange Commission
- source: https://www.sec.gov/edgar/search/
- beginner: The Securities and Exchange Commission: the US government agency that oversees the stock market and the companies listed on it.
- intermediate: The federal agency that enforces US securities laws, requires public companies to disclose financial and business information, and oversees exchanges, brokers and investment advisers. Company filings are public on its EDGAR system.
- advanced: Created by the Securities Exchange Act of 1934. It writes rules, reviews filings, brings civil enforcement actions and oversees self-regulatory organizations such as FINRA and the exchanges. EDGAR holds filings back to the 1990s.

## Proxy statement
- id: proxy
- aliases: proxy statement, DEF 14A
- source: https://www.sec.gov/edgar/search/
- beginner: A document a company sends shareholders before a vote, explaining what they are voting on, such as board members or executive pay.
- intermediate: A filing (Form DEF 14A) sent before a shareholder meeting, describing the matters up for a vote: director elections, executive pay ("say on pay"), auditor approval and shareholder proposals.
- advanced: Required under Section 14(a) of the Exchange Act. It discloses executive compensation tables, related-party transactions and board structure. Contested elections bring competing proxies, and merger votes use a separate merger proxy.

## Form 4
- id: form_4
- aliases: Form 4, insider transaction, insider trade
- source: https://www.sec.gov/edgar/search/
- beginner: A form company insiders, like top executives and directors, file to report when they trade the company's shares.
- intermediate: An SEC filing that officers, directors and owners of more than 10% of a company's shares must submit within two business days of trading its stock. Many trades are planned in advance or relate to pay.
- advanced: Required by Section 16(a). Transaction codes separate open-market trades (P, S) from option exercises (M), tax withholding (F) and gifts (G). Trades under a Rule 10b5-1 plan are flagged, since they were scheduled ahead of time.

## Risk factors
- id: risk_factors
- ask: What are risk factors in a company filing?
- aliases: risk factors, risk factor
- source: https://www.sec.gov/edgar/search/
- beginner: The part of a company's yearly and quarterly reports that describes the main risks the company sees to its business.
- intermediate: Item 1A of the 10-K (and updates in the 10-Q), where a company describes the material risks to its business, finances and stock. Added, removed or reworded risk factors show what management now discusses.
- advanced: Required by Regulation S-K Item 105, which asks for material, company-specific risks under headings, with a summary when the section runs past 15 pages. Much of the language is boilerplate, so changes between filings are often more informative than the full text.

## MD&A
- id: mdna
- aliases: MD&A, Management's Discussion and Analysis
- source: https://www.sec.gov/edgar/search/
- beginner: The part of a company's report where its managers explain, in words, what happened to the business during the period and why.
- intermediate: Management's Discussion and Analysis is a section of the 10-K and 10-Q in which management explains results, changes in revenue and costs, cash and financing, and known trends or uncertainties.
- advanced: Required by Regulation S-K Item 303. It must discuss known trends, events and uncertainties reasonably likely to affect results, liquidity and capital resources, plus critical accounting estimates. It is a key place to compare management's own explanations over time.

## Stock index
- id: stock_index
- aliases: stock index, market index, benchmark index
- kb: index-funds-vs-etfs
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: A list of stocks whose combined prices are tracked as one number, used to show how a part of the market is doing.
- intermediate: A weighted basket of securities, such as the S&P 500 or the Nasdaq Composite, calculated by an index provider. Index funds try to match its return, and it is used as a benchmark to compare other investments with.
- advanced: Weighting can be by market cap (usually float-adjusted), price or equal weight. Providers set rules for which stocks are added or removed, and price indexes leave out dividends while total-return versions include them.

## S&P 500
- id: sp500
- ask: What is the S&P 500?
- aliases: S&P 500
- kb: index-funds-vs-etfs
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: A stock index made up of about 500 of the largest US companies. People often use it to describe how the US stock market did.
- intermediate: An index of about 500 large US companies, weighted by market value, maintained by S&P Dow Jones Indices. It covers roughly 80% of the value of US-listed stocks and is a common benchmark.
- advanced: Float-adjusted market-cap weighted, with a committee applying size, liquidity and profitability rules. A few of the largest companies make up a large share of the index, and the headline level is a price index that excludes dividends.

## Nasdaq
- id: nasdaq
- aliases: Nasdaq Composite, Nasdaq-100, Nasdaq
- source: https://www.investor.gov/introduction-investing/investing-basics/how-stock-markets-work
- beginner: Nasdaq is a US stock exchange. The Nasdaq Composite is an index of almost all the stocks listed on it, many of them technology companies.
- intermediate: The Nasdaq Stock Market is an electronic exchange. Its Composite index includes nearly all its listed common stocks; the Nasdaq-100 includes the 100 largest non-financial companies listed there.
- advanced: Both indexes are market-cap weighted, the Nasdaq-100 with a modified weighting that caps the largest members. The Composite has thousands of members, and both lean heavily toward technology and communication companies.

## Dow Jones Industrial Average
- id: dow
- ask: What is the Dow Jones Industrial Average?
- aliases: Dow Jones Industrial Average, Dow Jones, Dow industrials
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: A stock index of 30 large, well-known US companies, one of the oldest measures of the stock market.
- intermediate: An index of 30 large US companies chosen by a committee at S&P Dow Jones Indices. Unlike most indexes, it is weighted by share price, not company size.
- advanced: Price-weighted: a member's influence depends on its share price, adjusted by a divisor for splits and changes. A high-priced stock moves the index more than a larger company with a lower share price, and 30 members limit its breadth.

## ETF
- id: etf
- aliases: ETF, exchange-traded fund, exchange-traded funds
- kb: index-funds-vs-etfs
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: An exchange-traded fund: a basket of investments, such as many stocks or bonds, that trades on an exchange like a single stock.
- intermediate: A fund holding a portfolio of securities whose shares trade on an exchange throughout the day at market prices. Many track an index; others are actively managed. Costs are shown as an expense ratio.
- advanced: Large institutions called authorized participants create and redeem shares in kind, a process meant to keep the market price close to net asset value, though the two can differ. Leveraged and inverse ETFs reset daily, so their returns over longer periods differ from the multiple implied.

## Index fund
- id: index_fund
- aliases: index fund
- kb: index-funds-vs-etfs
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: A fund that holds the stocks or bonds in an index, such as the S&P 500, so its results follow that index.
- intermediate: A mutual fund or ETF whose strategy is to replicate an index's holdings and return, rather than having managers pick investments. Like any fund, an index fund has costs, shown as its expense ratio.
- advanced: Replication can be full or by sampling; the gap from the index's return is tracking difference, and its variability is tracking error. Costs, cash drag and securities lending income all contribute to that gap.

## Mutual fund
- id: mutual_fund
- aliases: mutual fund
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: A pool of money from many investors that a fund company invests in stocks, bonds or other assets.
- intermediate: An investment company that pools money to own a portfolio of securities. Shares are priced once a day at net asset value (NAV) after the market closes, and the fund charges fees shown as an expense ratio.
- advanced: Registered under the Investment Company Act of 1940. Funds distribute realized capital gains to shareholders each year, which can be taxable in taxable accounts, and share classes differ in sales loads and 12b-1 fees.

## Expense ratio
- id: expense_ratio
- aliases: expense ratio
- kb: expense-ratios
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: The yearly cost of owning a fund, shown as a percentage of the money invested. A 0.10% expense ratio is $1 a year for every $1,000.
- intermediate: A fund's annual operating expenses (management fees, administration and other costs) as a percentage of its average net assets. It is taken out of the fund's assets, so returns are reported after it.
- advanced: The gross figure is before fee waivers and the net figure after. It excludes trading costs inside the fund and any sales loads, which the prospectus fee table shows separately.

## Volatility
- id: volatility
- aliases: volatility, volatile
- kb: market-volatility-and-drawdowns
- source: https://www.finra.org/investors/investing/investing-basics/volatility
- beginner: How much and how quickly prices move up and down. A stock that often moves 3% in a day is more volatile than one that usually moves less than 1%.
- intermediate: A measure of how widely an investment's price has varied, usually the standard deviation of its returns over a period, expressed as a yearly percentage.
- advanced: Historical (realized) volatility is measured from past returns; implied volatility is derived from option prices. Volatility tends to cluster in time, and it does not separate moves up from moves down.

## VIX
- id: vix
- aliases: VIX, Cboe Volatility Index
- kb: market-volatility-and-drawdowns
- source: https://www.finra.org/investors/investing/investing-basics/volatility
- beginner: A number that measures how much the options market expects US stock prices to swing over the next month. It is often called the market's "fear gauge".
- intermediate: The Cboe Volatility Index, calculated from S&P 500 option prices. It shows the market's expected volatility of the S&P 500 over the next 30 days, as a yearly percentage.
- advanced: Derived from a strip of out-of-the-money S&P 500 options, so it reflects both expected volatility and the premium investors pay for protection. It can't be held directly, and products linked to VIX futures behave differently from the index.

## Market correction
- id: correction
- aliases: market correction, stock market correction
- kb: market-volatility-and-drawdowns
- source: https://www.finra.org/investors/investing/investing-basics/volatility
- beginner: A drop of 10% or more in a market index from its most recent high.
- intermediate: A decline of at least 10% (and less than 20%) in an index from its latest peak. A decline of 20% or more is usually called a bear market.
- advanced: A convention, not a formal definition: the threshold is measured on closing prices from the most recent closing high, and the label is applied only after the fact. Corrections have varied widely in length and depth.

## Bear market
- id: bear_market
- aliases: bear market
- kb: market-volatility-and-drawdowns
- source: https://www.finra.org/investors/investing/investing-basics/volatility
- beginner: A period when a broad market index has dropped 20% or more from its most recent high.
- intermediate: A decline of 20% or more in a broad index from its latest peak, usually measured on closing prices. It ends, by common convention, when the index rises 20% from its low.
- advanced: A convention measured on closing levels, dated after the fact. Past bear markets have ranged from weeks to years in length and in depth, and some occurred without a recession.

## Bull market
- id: bull_market
- aliases: bull market
- kb: market-volatility-and-drawdowns
- source: https://www.finra.org/investors/investing/investing-basics/volatility
- beginner: A period when a broad market index has gone up 20% or more from a recent low.
- intermediate: A rise of 20% or more in a broad index from its latest low, usually measured on closing prices. It is often described as lasting until the next 20% decline.
- advanced: A convention dated after the fact from closing levels. The length and size of past bull markets vary widely, and the label describes past prices only.

## Short interest
- id: short_interest
- aliases: short interest, short selling, short sellers, short seller
- source: https://www.finra.org/investors/investing/investment-products/stocks
- beginner: Short selling is borrowing shares and trading them away, hoping to return them later after the price falls. Short interest is how many shares are currently borrowed this way.
- intermediate: The number of shares sold short and not yet covered, reported twice a month by FINRA. It is often shown as a percentage of the float or as "days to cover" (short interest divided by average daily volume).
- advanced: Short sellers pay borrowing fees and must return shares on demand, and losses on a short position have no fixed cap. Reported short interest lags by about two weeks and does not include derivatives positions.

## Pre-market and after-hours trading
- id: extended_hours
- ask: What is pre-market and after-hours trading?
- aliases: pre-market, premarket, after-hours, extended-hours, extended hours
- source: https://www.investor.gov/introduction-investing/investing-basics/how-stock-markets-work
- beginner: Trading that happens before the regular market opens at 9:30 a.m. or after it closes at 4 p.m. Eastern.
- intermediate: Trading in US stocks outside the regular 9:30 a.m. to 4 p.m. Eastern session, through electronic networks. Many companies release earnings during these hours, so prices can change before the regular session.
- advanced: Fewer participants and thinner order books mean wider bid-ask spreads and larger price moves on small volume. Extended-hours prices don't set the official close, and some order types aren't accepted.

## Federal funds rate
- id: fed_funds
- ask: What is the federal funds rate?
- aliases: federal funds rate, fed funds rate, Fed funds rate, federal funds target range, policy rate
- kb: bond-yields-and-interest-rates
- source: https://www.federalreserve.gov/monetarypolicy/openmarket.htm
- beginner: The interest rate the Federal Reserve sets as a target for overnight loans between banks. Changes to it affect many other rates, such as those on savings accounts and loans.
- intermediate: The target range the Federal Open Market Committee sets for the overnight rate banks charge each other on reserves. Moves are announced after FOMC meetings, usually in steps of 0.25 percentage points (25 basis points).
- advanced: Set as a range and steered with administered rates: interest on reserve balances and the overnight reverse repo rate. The effective federal funds rate is a volume-weighted median of actual trades, published daily by the New York Fed.

## FOMC
- id: fomc
- aliases: FOMC, Federal Open Market Committee
- kb: bond-yields-and-interest-rates
- source: https://www.federalreserve.gov/monetarypolicy/fomc.htm
- beginner: The Federal Open Market Committee: the group at the Federal Reserve that meets eight times a year to set its key interest rate.
- intermediate: The Federal Reserve's monetary policy committee: the seven Board governors plus five of the twelve regional bank presidents. It sets the federal funds target range and announces decisions in a statement after each meeting.
- advanced: Eight scheduled meetings a year, with minutes three weeks later and a Summary of Economic Projections, including the "dot plot", at four of them. The New York Fed president votes at every meeting; the other bank presidents rotate.

## Federal Reserve
- id: fed
- ask: What is the Federal Reserve?
- aliases: Federal Reserve, Fed
- kb: bond-yields-and-interest-rates
- source: https://www.federalreserve.gov/monetarypolicy.htm
- beginner: The Federal Reserve, often called the Fed, is the central bank of the United States. It sets key interest rates and oversees banks.
- intermediate: The US central bank. It conducts monetary policy toward its goals of maximum employment and stable prices (2% inflation over time, by its PCE measure), supervises banks and runs parts of the payment system.
- advanced: A Board of Governors in Washington plus twelve regional Reserve Banks. Policy tools include the federal funds target range, administered rates, balance-sheet changes (quantitative easing or tightening) and forward guidance.

## Basis point
- id: basis_point
- aliases: basis point, bps
- source: https://www.federalreserve.gov/monetarypolicy/openmarket.htm
- beginner: One hundredth of one percentage point. 25 basis points is 0.25 percentage points, so a rate going from 4.00% to 4.25% rose by 25 basis points.
- intermediate: A unit equal to 0.01 percentage point, used for interest rates, yields and fees to avoid confusing percentage changes with percentage-point changes. 100 basis points equal one percentage point.
- advanced: Used to quote rate moves, yield spreads, fees and expense ratios. A change from 2% to 3% is 100 basis points, or a 50% relative increase; quoting in basis points removes that ambiguity.

## Rate cut and rate hike
- id: rate_change
- ask: What are rate cuts and rate hikes?
- aliases: rate cut, rate hike, rate increase, rate decrease
- kb: bond-yields-and-interest-rates
- source: https://www.federalreserve.gov/monetarypolicy/openmarket.htm
- beginner: A rate cut is when a central bank lowers its main interest rate; a rate hike is when it raises it.
- intermediate: A change in the federal funds target range announced by the FOMC, most often by 0.25 percentage points. Lower rates make borrowing less costly; higher rates make it more costly.
- advanced: Changes move the target range and the administered rates that keep the effective rate inside it. Market expectations of future changes, visible in futures prices, are often already reflected in yields before a decision is announced.

## CPI (Consumer Price Index)
- id: cpi
- aliases: CPI, Consumer Price Index, consumer price index, consumer prices
- kb: inflation-and-cpi
- source: https://www.bls.gov/cpi/
- beginner: The Consumer Price Index measures how much the prices of everyday goods and services, like food, rent and gas, have changed. It is the most watched measure of inflation in the US.
- intermediate: A monthly index from the Bureau of Labor Statistics tracking prices of a basket of goods and services bought by urban consumers. The headline number is usually the change from a year earlier and from the month before.
- advanced: CPI-U covers about 93% of the US population. Shelter is the largest component, measured through rents and owners' equivalent rent. It uses fixed basket weights updated yearly, unlike PCE, which allows more substitution between goods.

## Core inflation
- id: core_inflation
- aliases: core inflation, core CPI, core PCE
- kb: inflation-and-cpi
- source: https://www.bls.gov/cpi/
- beginner: Inflation measured without food and energy prices, which tend to jump around a lot from month to month.
- intermediate: An inflation measure, such as core CPI or core PCE, that excludes food and energy prices. It is used to see the underlying trend in prices because those two categories are volatile.
- advanced: Exclusion measures remove volatile components; trimmed-mean and median measures (from the Dallas and Cleveland Feds) remove the extremes each month instead. The Fed's 2% goal refers to headline PCE inflation, with core PCE watched as a guide to the trend.

## Inflation
- id: inflation
- aliases: inflation, inflation rate
- kb: inflation-and-cpi
- source: https://www.bls.gov/cpi/
- beginner: The general rise in prices over time, which means each dollar buys a little less than before.
- intermediate: The rate at which the overall price level rises, usually measured as the yearly percentage change in an index such as CPI or PCE. The Federal Reserve's long-run goal is 2% a year, measured by PCE.
- advanced: Measured by several indexes that differ in coverage, weighting and formula (CPI, PCE, PPI, the GDP deflator). Expectations of inflation, from surveys and from the gap between regular and inflation-protected Treasury yields, are watched alongside the actual figures.

## PCE price index
- id: pce
- aliases: PCE, PCE price index, personal consumption expenditures
- kb: inflation-and-cpi
- source: https://www.federalreserve.gov/monetarypolicy.htm
- beginner: A measure of how prices paid by US households have changed. It is the inflation measure the Federal Reserve uses for its 2% goal.
- intermediate: The personal consumption expenditures price index, published monthly by the Bureau of Economic Analysis. It covers a broader range of spending than CPI, including spending made on households' behalf, such as employer-paid health care.
- advanced: A chain-weighted index, so its weights adjust as spending shifts between goods, and it gives shelter a smaller weight than CPI. PCE inflation has usually run somewhat below CPI inflation.

## PPI (Producer Price Index)
- id: ppi
- aliases: PPI, Producer Price Index, producer prices
- kb: inflation-and-cpi
- source: https://www.bls.gov/ppi/
- beginner: The Producer Price Index measures how much the prices businesses receive for their goods and services have changed.
- intermediate: A monthly Bureau of Labor Statistics index of selling prices received by US producers. The headline "final demand" index covers goods, services and construction sold to final users.
- advanced: Measures prices from the seller's side, excluding sales taxes, and includes stages of processing from raw materials to finished goods. Some PPI components feed into the PCE price index, such as portfolio management and health care services.

## GDP
- id: gdp
- aliases: GDP, gross domestic product
- source: https://www.federalreserve.gov/monetarypolicy.htm
- beginner: Gross domestic product: the total value of all goods and services a country produces. When it grows, the economy is getting bigger.
- intermediate: The market value of final goods and services produced in a country over a period. US GDP is published quarterly by the Bureau of Economic Analysis, with growth usually shown as an annualized percentage after inflation ("real" GDP).
- advanced: Estimated three times per quarter (advance, second, third) and revised in annual updates. Real GDP removes inflation using a chain-weighted price index; quarterly growth is annualized, so a 0.5% quarterly change is reported as about 2%.

## Recession
- id: recession
- aliases: recession
- source: https://www.federalreserve.gov/monetarypolicy.htm
- beginner: A period when the economy shrinks: businesses produce less, and more people lose their jobs.
- intermediate: A significant, widespread decline in economic activity lasting more than a few months. In the US, the official start and end dates are set by a committee of the National Bureau of Economic Research, usually long after the fact.
- advanced: The NBER weighs depth, diffusion and duration across measures such as payrolls, real income, spending and industrial production. Two straight quarters of falling real GDP is a common shorthand, not the official definition.

## Jobs report
- id: jobs_report
- aliases: jobs report, employment report, nonfarm payrolls
- source: https://www.bls.gov/ces/
- beginner: A monthly government report on how many jobs the US economy added or lost, and on the unemployment rate.
- intermediate: The Bureau of Labor Statistics' Employment Situation report, usually released on the first Friday of the month. It includes nonfarm payrolls (jobs added, from a survey of employers), the unemployment rate and average hourly earnings.
- advanced: Two surveys: the establishment survey (payrolls, hours, earnings) and the household survey (unemployment, participation). Payroll figures are revised in the next two months and benchmarked once a year, and revisions can be large.

## Unemployment rate
- id: unemployment_rate
- aliases: unemployment rate, jobless rate
- source: https://www.bls.gov/cps/
- beginner: The share of people who want a job and are looking for one but don't have one.
- intermediate: The number of unemployed people, meaning those without a job who looked for work in the past four weeks, divided by the labor force. It comes from the monthly household survey in the jobs report.
- advanced: The headline U-3 rate excludes discouraged workers and part-timers who want full-time work; U-6 includes them. Because it depends on who is in the labor force, changes in participation can move the rate.

## Bond
- id: bond
- aliases: bond, bonds, corporate bond, corporate bonds
- kb: bond-yields-and-interest-rates
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: A loan from an investor to a government or company. The borrower pays interest and returns the money on a set date.
- intermediate: A debt security that pays interest (the coupon) and returns its face value at maturity. Bond prices and yields move in opposite directions: when market interest rates go up, existing bonds' prices go down.
- advanced: Price sensitivity to rate changes is measured by duration. Credit ratings from agencies such as Moody's and S&P describe default risk, and corporate bonds are often quoted as a spread over Treasury yields of similar maturity.

## Yield
- id: yield
- aliases: yield, yields
- kb: bond-yields-and-interest-rates
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: The income an investment pays, shown as a percentage of its price. For a bond, it is the return earned based on the price paid for it today.
- intermediate: For bonds, usually the yield to maturity: the annual return if the bond is held to maturity and all payments are made. For stocks, the dividend yield. Yields go up when prices go down, and the reverse.
- advanced: Yield measures include current yield, yield to maturity, yield to worst and, for funds, the SEC 30-day yield. Each makes different assumptions about reinvestment, calls and fees, so yields are comparable only when measured the same way.

## Treasury yield
- id: treasury_yield
- ask: What is a Treasury yield?
- aliases: Treasury yield, Treasury yields, 10-year Treasury, 10-year yield, Treasuries
- kb: bond-yields-and-interest-rates
- source: https://www.federalreserve.gov/monetarypolicy.htm
- beginner: The interest rate the US government pays to borrow money through Treasury bonds. The 10-year Treasury yield is a key rate that many loans, like mortgages, are linked to.
- intermediate: The yield on US Treasury securities, which range from bills (a year or less) to notes (2 to 10 years) and bonds (20 to 30 years). Yields move every trading day as Treasuries change hands.
- advanced: The Treasury yield curve is used to price many other debts, which are quoted as spreads over it. Yields combine expected short-term policy rates with a term premium, and inflation-protected Treasuries (TIPS) separate real yields from inflation expectations.

## Yield curve
- id: yield_curve
- aliases: yield curve, inverted yield curve, inverted curve
- kb: bond-yields-and-interest-rates
- source: https://www.federalreserve.gov/monetarypolicy.htm
- beginner: A line showing the interest rates on government bonds of different lengths, from a few months to 30 years. When short-term rates are higher than long-term ones, the curve is called "inverted".
- intermediate: A plot of Treasury yields by maturity. Normally longer maturities yield more; an inverted curve, where short rates exceed long rates, has preceded several past US recessions, though not with consistent timing.
- advanced: Common spreads are 10-year minus 2-year and 10-year minus 3-month. Its shape reflects expected policy rates and term premiums, and steepening or flattening describes changes in the gap between maturities.

## Tariff
- id: tariff
- aliases: tariff, tariffs
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: A tax a country charges on goods brought in from other countries.
- intermediate: A duty on imported goods, usually a percentage of their value, paid by the importer. Tariffs change the cost of imported goods and materials, and other countries sometimes respond with tariffs of their own.
- advanced: Imposed in the US under laws such as Section 232 (national security), Section 301 (unfair trade practices) and emergency powers, with exclusions and court challenges common. Who bears the cost depends on pricing power along the supply chain.

## Diversification
- id: diversification
- aliases: diversification
- kb: diversification
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: Spreading money across many different investments so that no single one has too large an effect on the total.
- intermediate: Holding a mix of investments across companies, industries, asset classes and regions. Because they don't all move together, the combined value can vary less than a single holding. It does not ensure a profit or protect against loss.
- advanced: Reduces company-specific risk but not market-wide risk. The benefit depends on correlations between holdings, which have tended to rise during market stress. It does not ensure a profit or protect against loss.

## Capital gain
- id: capital_gain
- aliases: capital gain, capital gains, capital loss, capital losses
- kb: tax-advantaged-accounts
- source: https://www.investor.gov/introduction-investing/investing-basics/glossary
- beginner: The profit made when an investment is sold for more than was paid for it. Selling for less is a capital loss.
- intermediate: The difference between an investment's sale price and its cost basis. In US taxable accounts, gains on assets held more than a year are long-term and usually taxed at lower rates than short-term gains.
- advanced: Realized gains are taxed when the sale happens; unrealized gains are not. Losses can offset gains, with limits on offsetting ordinary income, and wash-sale rules disallow a loss when a substantially identical security is repurchased within 30 days. Rules depend on individual circumstances.

// Plain-English explanations for the stock card's figures (PRD F27, Story 3.11). This is the first slice of Story 11.2
// "Learn as you read": static text, no AI at read time. Each line describes what a number is; none says what a value
// means for the stock or what to do (NFR1, FR20). Founder approves wording changes.

export const FIGURE_GLOSSARY = {
  price:
    "The latest price, and how much it changed from the previous trading day's closing price.",
  pe: "Price-to-earnings: the share price divided by the company's earnings per share over the last 12 months.",
  forward_pe:
    "The share price divided by analysts' estimate of earnings per share for the next 12 months.",
  eps: "Earnings per share: the company's profit over the last 12 months divided by its number of shares.",
  revenue:
    "The company's total sales over the last 12 months. Here it is worked out from market value and the price-to-sales ratio, so it is approximate.",
  market_cap: "Market value: the share price times the number of shares the company has issued.",
  range_52w:
    "The highest and lowest prices of the past 52 weeks, and where the latest price sits between them.",
  beta: "How much the stock's price has tended to move compared with the overall market. A value of 1 means about as much as the market.",
  dividend_yield:
    "The yearly dividend per share divided by the share price, as a percentage, based on the latest declared dividend.",
  net_margin: "The share of revenue left as profit after all costs, over the last 12 months.",
  revenue_growth:
    "How much revenue over the last 12 months changed compared with the 12 months before.",
  eps_growth:
    "How much earnings per share over the last 12 months changed compared with the 12 months before.",
  debt_to_equity: "Total debt divided by shareholders' equity, from the latest balance sheet.",
  avg_volume: "The average number of shares traded per day over the last 10 trading days.",
  volume_vs_avg: "The latest day's trading volume compared with the average of the 10 trading days before it.",
  sma_50: "The average closing price over the last 50 trading days.",
  sma_200: "The average closing price over the last 200 trading days.",
  rsi: "Measures how fast and how much the price has moved over the last 14 days, on a 0–100 scale.",
} as const;

export type FigureId = keyof typeof FIGURE_GLOSSARY;

/** Words that must never appear in the figures' explanations or labels (trading signals, advice). */
export const FORBIDDEN_FIGURE_WORDS = [
  "overbought",
  "oversold",
  "golden cross",
  "death cross",
  "bullish",
  "bearish",
  "buy",
  "sell",
  "should",
  "undervalued",
  "overvalued",
  "cheap",
  "expensive",
  "signal",
];

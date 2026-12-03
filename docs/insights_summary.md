# Insights Summary — Project 28 (Website Traffic & User Behaviour)

> **Synthetic Data Disclosure:** All metrics, conversion rates, bounce rates, and revenue figures below are derived from **synthetically generated web analytics logs** (`src/generate_sample_data.py`). Behavioural patterns reflect the simulator's configured distributions rather than live production traffic.

## 1. Executive KPIs

| Metric | Value |
|---|---:|
| Total Clean Sessions | 1,593 |
| Unique Visitors | 750 |
| Total Page Views | 4,689 |
| Single-Page Bounce Sessions | 554 |
| Overall Bounce Rate | 34.78% |
| Average Session Duration | 346.43 sec (5.8 min) |
| Purchases (Completed Conversions) | 215 |
| Overall Conversion Rate | 13.50% |
| Total Revenue (USD) | $37,549.33 |
| Average Order Value (AOV) | $174.65 |

## 2. Conversion Funnel Performance

| Stage | Sessions | % of Total Visits | Step Drop-off % |
|---|---:|---:|---:|
| 1. Site Visit | 1,593 | 100.00% | — |
| 2. Product Viewed | 1,191 | 74.76% | 25.24% |
| 3. Added to Cart | 660 | 41.43% | 44.58% |
| 4. Checkout Started | 391 | 24.54% | 40.76% |
| 5. Purchase Complete | 215 | 13.50% | 45.01% |

## 3. Traffic Source & Channel Comparison

| Channel | Source / Medium | Sessions | Bounce Rate % | Conv. Rate % | Revenue (USD) |
|---|---|---:|---:|---:|---:|
| Organic Search | google / organic | 440 | 33.18% | 13.18% | $10,158.00 |
| Direct | direct / (none) | 321 | 28.97% | 16.20% | $9,001.61 |
| Paid Search | google / cpc | 273 | 34.43% | 10.99% | $4,949.18 |
| Social | linkedin / social | 140 | 48.57% | 10.71% | $2,841.28 |
| Social | facebook / social | 130 | 43.85% | 13.85% | $3,195.55 |
| Email | newsletter / email | 118 | 33.90% | 12.71% | $2,541.19 |
| Organic Search | bing / organic | 108 | 33.33% | 15.74% | $3,094.40 |
| Referral | partner_blog / referral | 63 | 31.75% | 15.87% | $1,768.12 |

## 4. Top Pages by Page Views

| Page Path | Category | Page Views | Entry Sessions | Landing Bounce % | Exit Sessions |
|---|---|---:|---:|---:|---:|
| `/products` | Catalog | 1,135 | 344 | 27.91% | 96 |
| `/` | Landing | 876 | 876 | 24.32% | 213 |
| `/product-detail` | Product | 756 | 0 | — | 96 |
| `/cart` | Conversion | 660 | 0 | — | 269 |
| `/checkout` | Conversion | 391 | 0 | — | 176 |
| `/blog` | Content | 267 | 267 | 52.06% | 139 |
| `/order-confirmation` | Conversion | 215 | 0 | — | 215 |
| `/pricing` | Product | 157 | 56 | 100.00% | 157 |
| `/about` | Company | 139 | 50 | 100.00% | 139 |
| `/contact` | Company | 93 | 0 | — | 93 |

## 5. Device Performance Breakdown

| Device | Sessions | Bounce Rate % | Purchases | Conv. Rate % | Revenue (USD) |
|---|---:|---:|---:|---:|---:|
| Desktop | 828 | 34.18% | 119 | 14.37% | $20,750.56 |
| Mobile | 635 | 35.12% | 78 | 12.28% | $13,478.72 |
| Tablet | 130 | 36.92% | 18 | 13.85% | $3,320.05 |

## 6. Key Analytical Findings & Recommendations

1. **Largest Funnel Bottleneck**: `5. Purchase Complete` exhibits the steepest step-level drop-off at **45.01%**. Streamlining form fields, shipping transparency, and guest checkout can directly lift overall conversion.
2. **Channel Quality Divergence**: `direct / (none)` (Direct) leads conversion rate at **16.20%**, whereas `linkedin / social` (Social) has the highest bounce rate (**48.57%**). Social landing pages need tighter ad-to-page message alignment.
3. **Content vs. Catalog Landing Bounce**: Visitors entering on `/blog` bounce significantly more often than visitors entering on `/` or `/products`, indicating an opportunity to embed clearer product CTAs inside blog posts.
4. **SQL vs. Python Verification**: SQL `LAG()` window-function sessionisation on `fact_events` independently reproduced **1,593** sessions, matching Python's **1,593** sessions with **0 discrepancy**.

# CFO Decision Memo

TO: CFO & Leadership, Zippto  
FROM: Analytics (Himanshu Mishra)  
DATE: December 24, 2026  
SUBJECT: Night Owl Audit — Kill Free Delivery & Pause Hyderabad/Gurugram Night Ops

## Decision
Charge INR 25 on all night orders. Pause night operations in Hyderabad and Gurugram.

## Eight-week action impact

| Night operations | Current fee mix | INR 25 on all orders |
|---|---|---|
| All cities | INR -631,513.43; change INR 0.00 | INR -237,663.43; change INR 393,850.00 |
| Pause HYD + GUR | INR -102,237.30; change INR 529,276.13 | INR 153,887.70; change INR 785,401.13 |

## Evidence
- Fixed costs drag night margin to INR -21.52/order versus day INR 97.17. HYD INR -52.14, GUR INR -50.65, BLR INR -1.77, MUM INR -9.41 per order.
- Free delivery lifted frequency 14.85% overall; Week 8 was -0.03% (p=0.994). Variable margin/user fell 30.96% (p=5.5e-48). AOV was flat; conversion was non-significant.
- Daytime halo lacks statistical support. Orders/user DiD -0.0530 (p=0.0889); GMV/user INR -31.69 (p=0.1102). The four-week forecast retains all four cities; both fee scenarios remain negative without pauses.

## Risks & Limitations
- The matrix holds volume constant. An INR 25 fee may reduce frequency versus the Week 8 baseline.
- Store exits may lag. Stranded overhead reduces the savings from pausing Hyderabad and Gurugram.
- Halo groups reflect post-launch adoption. The DiD is non-causal.
- Track on-time % and refund rate weekly after the change.

## 30/60-day plan
- 30 days: end the subsidy and pause Hyderabad/Gurugram nights. Track refunds and on-time delivery weekly.
- 60 days: review Bengaluru/Mumbai demand and margin; test a minimum order value or shorter 00:00–02:00 window.

[Live dashboard](https://zippto-night-owl-axzfiorbgfskon8qtunfcc.streamlit.app) | [GitHub](https://github.com/HMishraDev/zippto-night-owl)

Six tabs: Executive Summary, Filtered Explorer & Drill-Down (M5), Unit Economics (M2), Experiment & Novelty (M4), Halo & 4-Week Forecast, and 12 Questions & Data Audit. The explorer filters City, Hour Band, Week and Experiment Group; it recomputes Orders, GMV, AOV, Margin/Order, exact deduplicated Repeat Rate %, On-Time % and Refund Rate %. Drill down and export CSV. The What-If simulator defaults to INR 25 fee and INR 2,300 per store-night.

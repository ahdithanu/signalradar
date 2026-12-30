# Phase 1 data-source review (decision D3)

| | |
|---|---|
| Status | **D3a–D3e approved as recommended**, 2026-12-29. D3f is open. (Drafted 2026-12-13.) |
| Decides | Which sources Phase 1 extractors use, and the rules each one must follow |
| Builds on | [Phase 0 roadmap](phase-0-audit-and-roadmap.md) §8, D3: "Start narrow: your target lists (CSV) plus website and careers monitoring of those accounts plus one news source. Defer broad discovery." |
| Not | Legal advice. Every terms claim below comes from the provider's own pages as read on 2026-12-13. Terms change, so re-check before signing up and once a year after that. |

## 1. Summary

Choosing sources is the biggest risk to business value (roadmap §1, finding 2). The two target profiles need very different sources, and what the terms allow narrows the field a lot.

**Recommended Phase 1 source set:**

| # | Source | Signals | Cost | Terms verdict |
|---|---|---|---|---|
| 1 | Target-account CSV import | The accounts themselves | Free | Your own data |
| 2 | Own crawler on target domains (careers, locations, about/leadership, news pages) | Hiring, new branch, leadership change, announcements | Hosting only | OK with conditions (§6) |
| 3 | Public job-board endpoints of applicant-tracking systems (Greenhouse, Lever, Ashby, Workable) when an account uses one | Hiring | Free | OK with conditions |
| 4 | SEC EDGAR Form D filings | Funding (private offerings) | Free | OK |
| 5 | NewsAPI.ai (Event Registry): free evaluation first, then the paid plan if the hit rate earns it | News, press releases | Free evaluation, then from $90/month | OK on any paid plan |

**Deferred until the free sources are measured:** paid job-posting data (TheirStack). **Deferred past Phase 1:** permits and leases. A free pilot is possible for a few cities. Statewide permits and any lease tenant data need licences with unpublished prices (§4.6). **Retire:** the Crunchbase extractor. Its Basic API no longer issues keys, and the Enterprise licence doesn't allow showing data to clients (§4.5). **Ruled out:** scraping Indeed, LinkedIn or Google News, and any source whose terms limit use to internal or personal purposes (§5).

**The honest coverage picture:**
- **Profile A (small independent distributors).** Most of the signal will come from the companies' own websites. Expect national news, wires and funding data to find almost nothing for a three-branch private distributor. This is an inference until it's measured on the real account list.
- **Profile B (mid-market warehouse operators).** Jobs, news and Form D all have reasonable coverage. The most valuable job data sits on job boards whose terms forbid automated collection, though.

## 2. What the signals have to come from

The two profiles are described in general terms because this repository is public.

| | Profile A: independent industrial distributors | Profile B: mid-market warehouse operators (for a recruiting client) |
|---|---|---|
| Companies | 1 to 6 branches, private, family-owned, mostly US Midwest, simple websites | 3PLs, e-commerce brands running their own fulfillment, distribution-heavy manufacturers; 50 to 500 employees; US |
| Signals that matter | New branch or location, hiring, leadership change, acquisition | Open warehouse-manager roles in the last 7 days, expansions and new facilities, building permits, industrial leases, funding |
| Where those signals appear | The company's own site; local papers and trade press; occasionally a press release | Job boards and careers pages; press releases and business news; permit records; commercial real-estate news; SEC filings |

Today's real extractors cover neither profile. FMP's public-company M&A feed was paused under D2. The Crunchbase extractor needs a key that can no longer be issued (§4.5).

## 3. How sources were judged

For every source:
1. Is automated or programmatic access allowed?
2. Is commercial use allowed, including storing the data and showing it to paying clients?
3. Is attribution required?
4. What are the rate limits and fair-access rules?
5. What does it cost?
6. Does it cover the two profiles?

Verdicts:
- **OK**
- **OK with conditions**
- **Paid licence needed**
- **Not allowed**
- **Unclear**: treated as not allowed until clarified.

Quotes are kept short; follow the links for full text.

## 4. Findings

### 4.1 Target-account CSV

Your own list, so no third-party terms apply. This is the anchor for everything else: Phase 1 monitors known accounts and doesn't discover new ones (D3).

- **Required columns:** company name and domain. The domain is the key for crawling, job-board detection and deduplication.
- **Useful columns:** city and state, profile, branch count, careers-page URL if known.
- **No personal data is needed.** Contact data stays deferred to Phase 4 (D7).

### 4.2 Company websites (own crawler)

- **What governs it.**
  - robots.txt is a convention, not permission. [RFC 9309](https://www.rfc-editor.org/rfc/rfc9309.html) says its rules "are not a form of access authorization", so each site's own terms still apply.
  - In US case law, the live risk is breach of contract rather than anti-hacking law:
    - *hiQ v. LinkedIn* ended in 2022 with a finding that hiQ breached LinkedIn's User Agreement, followed by a consent judgment.
    - *Meta v. Bright Data* (January 2024) held that Meta's terms didn't prohibit logged-out collection of public data.
  - The practical reading is that low-volume, logged-out crawling of a company's public pages is low risk. Skip any site whose terms bind visitors and forbid automated access. This is an engineering judgment, not legal advice.
- **Structured job data.** Some careers pages embed schema.org `JobPosting` JSON-LD. [Google's guidelines](https://developers.google.com/search/docs/appearance/structured-data/job-posting) require it on the job's own page, with title, description, datePosted, hiringOrganization and jobLocation. That gives clean, dated postings without guessing at HTML.
  - Adoption is low. A 2023 W3C mailing-list post counted it on about 50,000 of 12 million domains.
  - So the crawler parses it when present and falls back to page-change detection.
- **Fit.** This is the best single source for profile A (branch pages, leadership pages, news pages) and a useful one for profile B.
- **Verdict:** OK with conditions. The conditions are the crawler rules in §6.

### 4.3 Job postings

| Source | Verdict | Terms (read 2026-12-13) | Cost | Fit |
|---|---|---|---|---|
| [Greenhouse Job Board API](https://developers.greenhouse.io/job-board.html) | OK with conditions | Read endpoints need no auth; "Requests may be rate limited". No terms aimed at third-party readers were found, so the verdict rests on the docs and robots.txt. | Free | Low for both profiles: mostly tech and venture-backed employers |
| [Lever Postings API](https://github.com/lever/postings-api) | OK with conditions | The README says postings "may be scraped by third parties"; robots.txt has a crawl delay of 1 second | Free | Same |
| Ashby, Workable public job endpoints | OK with conditions | Documented as public, with no auth and no third-party terms | Free | Same |
| SmartRecruiters, BambooHR, JazzHR | Unclear | Docs conflict, or the public JSON is undocumented | n/a | Treat their careers pages as part of the website crawl |
| Paylocity, Paycom, ADP, UKG, iCIMS | No public feed. iCIMS needs approval. | iCIMS's job-board XML feed needs approval and OAuth | n/a | Likely heavy use in profile B; their careers pages fall to the crawler, verdict Unclear |
| Indeed | **Not allowed** | [Terms](https://www.indeed.com/legal) (updated 29 Sep 2026), §D.21, forbid "any automated system (bots, scrapers, spiders, AI or Agentic AI)" without written permission | n/a | n/a |
| LinkedIn | **Not allowed** | The User Agreement §8.2 bars bots and applies to "Members and Visitors". The Job Posting API only posts jobs and isn't taking new partners. | n/a | n/a |
| [TheirStack](https://theirstack.com/en/docs/legal/terms-and-conditions) | OK with conditions (paid) | See the bullets below this table | 350 free credits a month (evaluation only); $69 for 10,000 credits; 1 credit per job | Good for B, partial for A |
| PredictLeads | OK with conditions (paid) | Terms (8 Dec 2026): use "in the products and services you offer". Not on pages "anyone can open without logging in". Take reasonable steps against copying, such as login, rate limits and blocking scrapers. | $0.04 to $0.0025 per credit | Good for B |
| Coresignal (self-serve) | Paid licence needed | "internal business purposes"; client display needs the separate master agreement | From $49 | B |
| Apollo job-postings endpoint | Not allowed for client display | [API terms](https://www.apollo.io/terms/api) (13 Aug 2024) license the APIs "solely for your internal business purposes" and bar "sharing", unless a separate agreement says otherwise | Custom plans only | B |

**TheirStack terms in detail:**
- Data may be shown "through the User's own products or services", including to the user's own customers (§4.11 and §4.12).
- No deletion is required when the relationship ends (§4.10).
- Our product must "identify TheirStack as the source" (§4.5). The job-posting exception covers job boards and career sites, which we are not.
- Our clients must be bound by written terms (§4.11).
- Free-plan data "may be used only internally to evaluate the Services" (§4.12).

**TheirStack's upstream sourcing is the real risk.** By its own source table, 38.72% of job records list indeed.com and 18.40% list linkedin.com. Counts overlap, because one job can have several sources. A licence from TheirStack doesn't cure a terms breach further upstream. If we buy it, link each signal to the employer's own posting where one exists, and ask for a warranty on data provenance.

### 4.4 News and press releases

| Source | Verdict | Terms | Cost | Notes |
|---|---|---|---|---|
| **[NewsAPI.ai / Event Registry](https://newsapi.ai/terms)** | **OK on any paid plan** | Terms (7 Oct 2026) allow "reports or apps for your own customers" without a reseller or OEM agreement. You may show "headlines, short excerpts, the source name, the publication date, a thumbnail image and a link". Storage has "no retention period". "Attribution to Event Registry is not required." After cancelling, stored data may be kept for internal use. Free access is "solely for evaluation and testing". | 2,000 free tokens once; then $90/month for 5,000 tokens. One token = one search of the last 30 days, returning up to 100 articles. | About 150,000 publishers. Its docs say it can search press releases, so no separate wire licence is needed (not yet tested). It doesn't grant publishers' rights, so keep excerpts short and link out. |
| [GDELT](https://www.gdeltproject.org/about.html) | OK with conditions | Free for "any academic, commercial, or governmental use"; requires a citation and a link | Free | Throttled: in our test on 2026-12-13, two requests minutes apart both got HTTP 429 ("limit requests to one every 5 seconds"). Searches cover a rolling 3 months, capped at 250 results. This is the fallback, not the main source. |
| GNews | OK with conditions (paid) | Commercial use needs an active paid plan; "reasonable caching" allowed | From €49.99/month | About 80,000 sources |
| NewsAPI.org | Free plan not allowed; paid plan unclear | The developer plan "cannot be used in a staging or production environment". Terms dated 2020: "may not publicly release or disclose any data". | $449/month | |
| NewsData.io | Unclear | The terms bar using the API "on behalf of any third party", which is a problem for a consultancy serving clients | From $199.99/month | |
| mediastack | Unclear / risky | End users may only use the data for "their own personal use" | From $24.99/month | |
| Google News RSS | **Not allowed** | news.google.com/robots.txt disallows all paths; Google's terms forbid automated access against those instructions | n/a | |
| Bing News Search API | Not available | Retired 11 Aug 2025 | n/a | |
| PR Newswire, PRWeb (Cision) | Paid licence needed | Terms ban "any robot, spider…" and commercial use of the site; publisher feeds go through sales | Sales | Small private companies rarely issue wire releases anyway |
| EIN Presswire | Not allowed without a licence | Terms ban "automated or non-human means" and "revenue-generating" use | n/a | |
| Business Wire | Unclear | Terms and RSS pages returned 403 to every client we tried | n/a | |
| GlobeNewswire | Unclear | RSS feeds exist, but no terms for readers were found (the terms-of-use URL is a 404) | n/a | Ask before using |

**Rough token budget for NewsAPI.ai (an estimate, not measured).** One search per account per week is about 4.3 tokens a month. The 5,000-token plan covers about 1,100 accounts weekly or about 160 daily. If one query can cover several companies, it covers more; that hasn't been checked.

### 4.5 Funding

| Source | Verdict | Terms | Cost | Fit |
|---|---|---|---|---|
| **[SEC EDGAR](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data)**, Form D | **OK** | "Current max request rate: 10 requests/second". The SEC asks for a User-Agent with a company name and admin contact email. The APIs need no keys. EDGAR content is public information that "may be copied or further distributed". | Free | B: good for private raises. Form D reports the amount and date, not "Series B", so the signal should say "private offering of $X filed" and not guess the series. A: almost nothing. |
| Crunchbase API | **Paid licence needed; retire the extractor** | ["We are no longer offering our Basic API"](https://data.crunchbase.com/docs/crunchbase-basic): new keys can't be generated. The Enterprise licence allows only internal research and analysis. Showing data to clients needs a separate "Crunchbase for Applications" agreement, priced by number of end users, and data must be destroyed within 10 days of termination. | Custom | B plausible, A thin |

**Form D in practice.** New filings come from EDGAR's daily index files, filtered to form type D. Issuers are matched to target accounts by name and state through Phase 1's entity resolution, with a review queue. Companies file within 15 days of the first sale, and some never file, so a missing filing doesn't mean there was no raise.

### 4.6 Permits, leases, government and registry data

These are discovery sources: they surface companies that aren't on the list yet. D3 deferred broad discovery, but profile B leans on permits and leases, so it's worth knowing what they would take.

**Building permits.** Coverage is city by city, and the "owner" field usually names the property owner or developer, not the operator.

| Source | Verdict | Key facts |
|---|---|---|
| NYC Department of Buildings (NYC Open Data) | OK | NYC's FAQ: "There are no restrictions on the use of Open Data". The City may require the source to be named. Updated daily. Has cost, floor area and owner business name. |
| Chicago building permits | OK with conditions | Apps must show the City's disclaimer, and the City may require display to stop. Has cost and permit type, but no floor area. Tenant names appear only in free text. |
| Columbus OH | OK | Public domain (CC0). Has square footage, value and applicant business name. |
| Philadelphia | Unclear, leaning no | The City "reserves all rights", and its terms prohibit commercial use without written permission |
| Dallas, Detroit | Unclear | No licence stated. Dallas names only the contractor; Detroit has no names at all. |
| Houston, Indianapolis | No feed found | |
| Shovels.ai (national) | Paid licence needed | Self-serve plans ($599 and $999/month) are "solely for its internal business purposes". Showing data to clients needs an Enterprise licence; no price published. |
| Gryd (formerly BuildZoom), Construction Monitor | Paid licence needed | API access only on custom plans; no public licence terms for redistribution |

Socrata-hosted feeds need a free app token to avoid low per-IP throttling. Each city sets its own licence.

**Industrial leases.** Nothing authorized at scale names the tenant.

| Source | Verdict | Key facts |
|---|---|---|
| CoStar, LoopNet | Licence only | Terms (revised 5 Nov 2026) ban robots and storing "any portion of the Product into any database". Access needs a signed contract; no public API. |
| Crexi | Not allowed | The MSA bans automated data gathering |
| Commercial Observer, Bisnow, CRE Daily | Not allowed | Personal or internal use only, or no commercial use without consent |
| CBRE, JLL, Cushman & Wakefield, Colliers newsrooms | Not allowed | Scraping bans, or internal use only |
| Connect CRE | Unclear: ask in writing | Its RSS page allows display with attribution, but its site terms ban scraping and linking |
| NYC ACRIS (recorded lease memoranda) | OK | Names lessor and lessee, but NYC only, filed selectively, and no square footage |

**Government and registries:**
- **USAspending.gov:** OK for commercial use, no auth, but weak fit.
- **SAM.gov Entity API:** free key, 10 to 1,000 requests a day, federal registrants only.
- **State WARN notices:** fragmented, no national source, and they're layoff signals.
- **OpenCorporates:** ODbL share-alike; companies need a paid licence (from £225/month) with prominent attribution.

None of these fits either profile well enough for Phase 1.

**Assessment.**
- **Permits** can be piloted free for a few large cities (NYC, Columbus, and Chicago with its disclaimer). Statewide coverage for 15 states needs a vendor redistribution licence at an unpublished price.
- **Leases** can't be automated from authorized sources without a CoStar-class licence. News about lease signings and facility openings will partly reach us through the news source (§4.4). That's an estimate until it's measured.
- These claims come from one research pass on 2026-12-13 and haven't been re-checked the way §4.3 to §4.5 were.

## 5. Ruled out, and why

- **Scraping Indeed and LinkedIn.** Both sets of terms forbid automated collection, and LinkedIn's bind logged-out visitors. This applies to an AI agent browsing those sites on a schedule too: Indeed's terms name "AI or Agentic AI".
- **Google News RSS.** Its robots.txt disallows everything.
- **Sources licensed for internal or personal use only:**
  - Apollo's API terms;
  - Coresignal's self-serve terms;
  - Crunchbase Enterprise;
  - NewsData.io (no use on behalf of third parties);
  - mediastack (personal use for end users);
  - any provider's free tier.
  - Signal Radar shows data to paying clients, so these need a different contract.
- **Wire sites (PR Newswire, PRWeb, EIN Presswire)** without a licence. Their terms ban robots and commercial use. NewsAPI.ai's press-release search covers the same need.
- **Scraping commercial real-estate sites:** CoStar, LoopNet and Crexi, CRE news sites, and broker newsrooms. Every one checked bans automated collection or commercial reuse (§4.6).

## 6. Rules every Phase 1 extractor must follow

These rules go into code and tests, not only this document.

**Crawler (own website monitoring)**
1. **robots.txt** ([RFC 9309](https://www.rfc-editor.org/rfc/rfc9309.html)):
   - Fetch it before crawling a host, and cache it for at most 24 hours.
   - If it returns 4xx, the site has no rules.
   - If it returns 5xx or can't be reached, treat the whole site as disallowed.
   - Honor `Crawl-delay` when present.
2. **Identify ourselves.** Send a User-Agent such as `SignalRadarBot/1.0 (+https://<our-domain>/bot)`, where the page explains what we collect and how to opt out.
3. **Be gentle:**
   - at most 1 request per second per host;
   - each target site at most weekly;
   - only the allowlisted page types (careers, locations/branches, about/leadership, news);
   - at most about 10 pages per site per run;
   - 15-second timeouts and a 2 MB size cap;
   - conditional GETs (`ETag`, `If-Modified-Since`).
4. **Never log in, solve a CAPTCHA, or get around a paywall.** No JavaScript rendering in Phase 1. Careers widgets that need it are covered by the job-board endpoints instead, or simply missed, and that gap is recorded.
5. **A per-domain block list.** Sites whose terms forbid automated access, or that ask us to stop, are never fetched again.

**Evidence and storage (all sources)**

6. **Every signal links to evidence** (roadmap Phase 1 acceptance): source URL, retrieval time, SHA-256 content hash, and the `sources` registry entry.
7. **Show only a headline or a short excerpt** (about 300 characters at most) with a link to the original. Never store or show full article text.
   - For our own crawler, keep the latest normalized page text only as long as change detection needs it, and never display it.
8. **Attribution:**
   - GDELT needs a citation and link.
   - TheirStack, if bought, needs "source: TheirStack".
   - NewsAPI.ai needs none, but link to the publisher anyway.
   - These strings live on the registry entry, not in UI code.
9. **Every external call sends the required headers.** That includes the SEC's User-Agent with a contact address.
10. **No person records in Phase 1.** A leadership-change signal stores the role change and its excerpt. Stakeholder records wait for Phase 4 (D7).

**`sources` registry fields** (part of Phase 1's scope):
- key, name and kind (upload / crawler / api / feed);
- credibility tier;
- terms URL and the date the terms were checked;
- allowed-use note and attribution text;
- rate limit;
- `enabled`.

Proposed credibility tiers, which feed scoring v2:
1. **First party:** the company's own site, its job-board endpoint, an SEC filing, a government record.
2. **Licensed aggregator of established publishers or postings:** NewsAPI.ai, TheirStack.
3. **Anything else.**

## 7. Risks and open questions

1. **Coverage for profile A is unproven.** The recommendation leans on the companies' own websites because nothing else plausibly covers them. Measure before paying for anything: run the free sources (1 to 4 in §1) plus NewsAPI.ai's free evaluation tokens against the real list for 2 to 4 weeks, and record hits per source per profile.
2. **Upstream provenance of paid job data.** See §4.3. This is the main reason TheirStack is deferred rather than recommended now.
3. **Terms drift.** The registry stores the date the terms were checked. Re-check yearly, and before any plan change.
4. **Paid sources need your approval.** The V2 brief requires explicit human approval for paid operations. Nothing in this document signs up for anything.
5. **Counsel review.** Before charging clients for data collected this way, a short review by a lawyer of the crawler rules and vendor terms is cheap insurance.

## 8. Decisions

**Approved 2026-12-29:** D3a–D3e, each with the recommended option. D3f is still open.

The D3b approval covers the free evaluation only. Moving to the paid plan is a paid operation and needs its own approval once the hit rate is measured (§7, item 4). Creating the NewsAPI.ai account is also left to you.

| # | Decision | Recommendation | Status |
|---|---|---|---|
| D3a | Free core: CSV import, website crawler, job-board endpoints, SEC Form D | **Approve.** | Approved 2026-12-29 |
| D3b | News source | **NewsAPI.ai.** Start with the free evaluation tokens on the real list; move to the $90/month plan only if the hit rate justifies it. GDELT is the free fallback. | Approved 2026-12-29 (evaluation only) |
| D3c | Paid job-posting data | **Defer** until the free sources are measured on profile B. TheirStack is the first choice if needed; PredictLeads is the alternative. | Approved 2026-12-29 (deferred) |
| D3d | Crunchbase extractor | **Retire it** in a separate change: no new keys can be issued, and the licence wouldn't allow client display anyway. Funding comes from Form D. | Approved 2026-12-29; the change is not made yet |
| D3e | Permits and leases | **Keep them out of Phase 1.** They're discovery sources, and D3 deferred discovery. If profile B needs them, the next step is a separate item: pilot the free NYC and Columbus permit feeds, ask Connect CRE for written permission, and get Shovels Enterprise and CoStar quotes before promising statewide coverage. | Approved 2026-12-29 |
| D3f | Crawler and SEC contact identity | Choose the contact URL and email that go in User-Agent headers: a role address, not a personal one. | **Open** |

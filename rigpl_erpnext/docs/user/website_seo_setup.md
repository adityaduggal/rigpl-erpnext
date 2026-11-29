# Website SEO Setup

This guide sets up the SEO of www.rigpl.com for the first time. It has the server steps, the data to collect, and filled examples. Do the sections in order.

Only the role **Website Manager** can open the SEO records. The server steps need a person with access to the server.

The example values are from the test site. Check each value before you use it.

## 1. Before the release

1. All tests pass on the test site, and the **SEO Audit** on the test site has no fault that needs a code change.
2. The branch `feat/website-seo-schema` is merged into `version-13`. The release also has the RM difference limits change (#257). Check it too.
3. Collect the data of the next section.

## 2. Data to collect

These records are the source of the company data. The website shows these values to the public.

| Record | Field | Example |
|---|---|---|
| Website Settings | Title Prefix | `Rohit Cutting Tools` |
| Website Settings | Banner Image (the logo, a public file) | `/files/rohit_cutting_tools_logo_192x192.png` |
| Website Settings | Footer Items under the label `Social` | `https://www.linkedin.com/company/rohitcuttingtools/` |
| Website Settings | Website Theme, with a Primary Color | `rigpl-v12` |
| Company `RIGPL` | Email: one public address only | `sales@rigpl.com` |
| Company `RIGPL` | Phone No | `+918586923422` |
| Company `RIGPL` | Date of Establishment | 1963-12-28 |
| Company `RIGPL` | Default Holiday List, with a Weekly Off day | `Haryana` |
| Address `BGH-653` | Address lines, city, state, pincode, country | `653-656 Modern Industrial Estate`, `Bahadurgarh`, `Haryana`, `124507`, `India` |
| Address `BGH-653` | Phone: the first number is used | `+918586923422` |
| Address `BGH-653` | Latitude and Longitude | `28.691539`, `76.954634` |

Do not select an Address whose coordinates are `0`. Correct them first (see the **Help** button of SEO Settings).

A tracking image in **Website Settings** > Head HTML is on every page, so it also needs the alt attributes below. Without them, the SEO Audit lists each page.

```html
<noscript><img height="1" width="1" style="display:none" alt="" role="presentation"
src="https://www.facebook.com/tr?id=<pixel id>&ev=PageView&noscript=1"/></noscript>
```

Also agree on the return policy, the handling days and the transit days. They must be the same as on your published warranty and return page.

## 3. Server steps

Replace `<site>` with the site name.

1. Make a backup. Write down the current commit of the app.

```
bench --site <site> backup --with-files
git -C apps/rigpl_erpnext rev-parse HEAD
```

2. Check the public address of the site. The command must print `https://www.rigpl.com`.

```
bench --site <site> execute frappe.utils.get_url
```

3. If it prints another address, set it. Do this **before** the migrate, because the migrate writes the sitemap address into `robots.txt`. This setting also changes the links in the emails of the ERP. Make sure that this is correct if users work on `erp.rigpl.com`.

```
bench --site <site> set-config host_name https://www.rigpl.com
```

4. Get the new code of `version-13`.
5. Migrate with Node 14. Read the output. If it says `the SEO records are not created`, correct the reason and migrate again.

```
PATH=<folder of Node 14>/bin:$PATH bench --site <site> migrate --skip-search-index
```

Use `--skip-search-index` on each migrate that does not need a new website search index. Without it, the migrate opens every website page at the end, which takes a long time with thousands of products. To build the index later, run `bench --site <site> build-search-index`.

6. Clear the caches and restart.

```
bench --site <site> clear-cache
bench --site <site> clear-website-cache
bench restart
```

## 4. SEO Settings

Open **SEO Settings** and fill it.

| Field | Example |
|---|---|
| Site Name | `{{ site.brand }}` |
| Title Template | `{{ page.h1 }} \| {{ site.brand }}` |
| Description Template | `{{ page.h1 }}: information from {{ site.brand }}.` |
| Title Limit | 60 |
| Description Limit | 160 |
| Company | `RIGPL` |
| Company Addresses | `BGH-653` |
| Social Footer Group | `Social` |
| Variant Limit | 200 |
| Specifications Heading | `Specifications` |
| Variants Heading | `Sizes, Stock and Prices` |
| Price Valid Days | 30 |
| Handling Days (Min and Max) | 1 and 15 |
| Transit Days (Min and Max) | 1 and 5 |
| Return Policy | `MerchantReturnFiniteReturnWindow` |
| Return Days | 10 |
| Return Fees | `ReturnFeesCustomerResponsibility` |
| Return Method | `ReturnByMail` |
| Publish llms.txt | On |
| llms.txt Body | Keep the default text. Remove the lines that you do not want. |
| Denied AI Crawlers | `GPTBot` and `CCBot`, one on each line, only if these crawlers must not read the website. Empty: AI assistants can read it. |

## 5. Working hours file

Make one file for each address of **Company Addresses**. The name for `BGH-653` is `working_hours_BGH-653.csv`. Attach it to the Address.

```csv
day,opens,closes
Monday,09:00,17:30
Tuesday,09:00,17:30
Wednesday,09:00,17:30
Thursday,09:00,17:30
Friday,09:00,17:30
Saturday,09:00,13:00
Sunday,,
area_served,India;Nepal
```

## 6. SEO Rules

The migrate creates the default rules. Open each one and check it. The next rules are examples of changes. Make them only if you need them.

A page uses **one** rule. A new rule with a higher Priority replaces the whole default rule, so also add its **Schema Templates**.

**Another title for one group of products:**

| Field | Value |
|---|---|
| Rule Name | `Carbide product pages` |
| Reference DocType | `Website Item` |
| Route Pattern | `carbide-tools/*` |
| Priority | 20 |
| Title Template | `{{ item.name if item.is_template else item.code ~ ' - ' ~ item.category }}` |
| Description Template | `Buy {{ item.name }} from {{ site.brand }}. Category: {{ item.category }}.` |
| OG Type Template | `product` |
| Schema Templates | `Product Group`, `Product` |

**A page type that has no default rule:**

| Field | Value |
|---|---|
| Rule Name | `Blog category pages` |
| Reference DocType | `Blog Category` |
| Priority | 10 |
| Title Template | `{{ page.h1 }} \| {{ site.brand }}` |
| Description Template | `Articles about {{ page.h1 }} from {{ site.brand }}.` |

**Hide a group of pages from search engines.** The sitemap also removes them.

| Field | Value |
|---|---|
| Rule Name | `Hidden campaign pages` |
| Route Pattern | `campaign/*` |
| Priority | 30 |
| Robots Template | `noindex, follow` |

**The default product title** has no dimensions, for example `HSS Flat End Mills HR2XGSE00FD3`. See **Product titles** in the **Help** button of an SEO Rule.

## 7. Schema Templates

The migrate creates the default templates. Check them with **Preview** on these pages: the home page, a template product page, a variant, an Item Group, a blog post and `/contact`.

**A new template for service pages.** First make the part that it links to.

| Field | Value |
|---|---|
| Template Name | `Service Country` |
| Schema Type | `Country` |
| Applies To | Component |

| Property | Value Type | Value |
|---|---|---|
| name | Expression | `site.organization.address.country_code` |

Then make the template of the page.

| Field | Value |
|---|---|
| Template Name | `Service Page` |
| Schema Type | `Service` |
| Applies To | Page Type |
| ID Expression | `{{ page.url }}#service` |

| Property | Value Type | Value or Linked Template |
|---|---|---|
| name | Expression | `page.h1` |
| url | Expression | `page.url` |
| provider | Template | `Company Ref` |
| areaServed | Template | `Service Country` |

A Page Type template shows only on the pages of an SEO Rule that lists it. Make the rule `Service pages` with Route Pattern `services/*`, Priority `20`, Title Template `{{ page.h1 }} | {{ site.brand }}` and Schema Templates `Service Page`.

**Questions and answers (FAQ):**

1. Open the Schema Template `FAQ Page` and tick **Enabled**.
2. Open a Web Page and add the block **RIGPL FAQ**.
3. Type each question and its answer, then save.
4. Preview `FAQ Page` with the route of that page.

## 8. Change one page only

Use the fields **Meta Title**, **Meta Description** and **Meta Image** of the page. For a page without these fields, make a **Website Route Meta**. Its name is the route, for example `about`.

| Key | Value |
|---|---|
| title | `About Rohit Cutting Tools: Since 1963` |
| description | `Rohit Industries Group makes cutting tools in Bahadurgarh, India.` |
| robots | `index, follow` |

## 9. Checks before you finish

1. `/sitemap.xml`, `/robots.txt` and `/llms.txt` show addresses that start with `https://www.rigpl.com`.
2. Run the Google **Rich Results Test** and the **Schema.org validator** on the 6 pages of section 7. There are 0 errors.
3. Open the report **SEO Audit**, click **Run Audit Now**, and correct the faults.
4. Verify the website in **Google Search Console** and **Bing Webmaster Tools**, and submit the sitemap (see **Sitemap Help**).
5. For one week, look at the **Error Log** each day for `Schema error` and `SEO audit failed`.

Tell the website editors: a save now stops a **new** image that has no alt text. See the **Help** button of an SEO Rule.

## 10. Go back

Use this only if the website has a serious fault.

1. Check out the commit that you wrote down, migrate, and restart.
2. Open **Website Settings** > Robots.txt and remove the lines from `# BEGIN RIGPL SEO` to `# END RIGPL SEO`.
3. Clear the website cache.

Restore the backup only if data is damaged. A restore loses all ERP transactions that are newer than the backup.

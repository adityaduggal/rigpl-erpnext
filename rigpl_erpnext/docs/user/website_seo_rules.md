# SEO Rules

An **SEO Rule** sets the title, description and other meta tags of one page type. The values for the whole website are in **SEO Settings**: see its **Help** button. A change needs no code deploy.

Only the role **Website Manager** can open them.

## Field-wise explanation

Read this first if SEO is new to you.

| Word | Meaning |
|---|---|
| SEO | The work that helps people find your pages in Google, Bing and other search engines. |
| Meta tag | Text in the page code. The visitor does not see it. Search engines and social apps read it. |
| Route | The part of the address after the website name. In `rigpl.com/hss/flat-end-mills` it is `hss/flat-end-mills`. |
| Template | Text with blanks that the system fills for each page. `{{ page.h1 }}` is a blank. |

**One page uses one rule only.** An empty field in that rule does not take its value from a rule with a lower priority. When you make a new rule for some pages, copy each field that you want to keep, also the **Schema Templates** rows.

### Rule Name

The name of the rule, for your own use. Visitors and search engines do not see it. Each name must be different.

Example: `HSS product pages`.

Do not rename a default rule. **Create Missing Records** looks for the default name and creates that rule again.

### Enabled

Tick it to use the rule. Clear it to stop the rule and keep its text.

Example: clear it while you write a new rule that is not ready.

### Priority

A number. When two rules match the same page, the higher number wins. Empty is `0`. The default rules have `10`, and the home page and route rules have `20`.

Example: `Product pages` has `10`. Your rule `HSS product pages` has `20`, so each HSS product uses your rule.

### Reference DocType

The kind of record behind the page.

| Value | Pages |
|---|---|
| `Website Item` | Product pages, templates and variants |
| `Item Group` | Category pages |
| `Web Page` | Pages made with Web Page |
| `Blog Post` | Blog articles |

Leave it empty for a page that has no record, such as `/about`. Then set **Route Pattern**.

### Route Pattern

Limits the rule to some addresses. Write the route only, without the website name and without `/` at the start. `*` stands for any text. Capital and small letters are different.

| Route Pattern | Matches | Does not match |
|---|---|---|
| `about` | `about` | `about-us` |
| `contact*` | `contact`, `contact-us` | `about/contact` |
| `blog/*` | each blog article | `blog` (the list page) |
| `hss/*` | each page below `hss/` | `carbide/flat-end-mills` |
| `carbide/flat-end-mills*` | `carbide/flat-end-mills`, `carbide/flat-end-mills-3x` and the pages below them | `carbide/radius-end-mills` |
| `carbide/flat-end-mills/*` | only the pages below `carbide/flat-end-mills/` | the category page itself, and `carbide/flat-end-mills-3x` |

A rule needs a **Reference DocType**, a **Route Pattern** or both. With both, a page must match both.

### Sample Route

One real page that the rule applies to. When you save, the system fills the **Title** and **Description** templates with the data of that page and warns you if the text is too long. It does not change which pages use the rule.

Example: `hss/flat-end-mills/m2-hss-flat-end-mills-metric`.

Without it, the system checks only a text that has no `{`.

### Title Template

The blue heading of a search result and the text on the browser tab. Keep it at 60 characters or less. Make it different on each page.

Text for category pages:

```
{{ category.name }} | {{ site.brand }}
```

Result: `Carbide Flat End Mills | Rohit Cutting Tools`.

### H1 Template

The big heading that the visitor reads on the page. It is also the last step of the breadcrumb (the trail `Home / HSS / Flat End Mills`). Leave it empty to keep the title of the record. Most rules can leave it empty.

Text for category pages:

```
Buy {{ category.name }}
```

Result: `Buy Carbide Flat End Mills`.

In the other templates, `page.h1` stays the title of the record.

### Description Template

The two lines below the heading of a search result. Write a sentence that makes a buyer click. Keep it at 160 characters or less. Search engines can show other text from the page.

Text for product pages:

```
{{ item.name }} in stock at {{ site.brand }}. Send an enquiry for price and delivery.
```

Text for web pages:

```
{{ page.h1 }}: information from {{ site.brand }}.
```

### Canonical Template

Tells search engines which address is the main one when two pages show almost the same content. **Leave it empty if you are not sure.** A wrong value can remove a page from the search results.

The page stays at its own address (the normal case, also when empty):

```
{{ page.route }}
```

All pages of the rule point to one main page. Use it with a narrow Route Pattern, for example for an old copy of a catalog page:

```
catalog
```

You can write a route or a full address. A route becomes a full address.

### Robots Template

Tells search engines what they can do with the page. **Leave it empty for each page that people must find.**

| Text | Effect |
|---|---|
| empty | The page can show in search results. |
| `noindex,follow` | The page does not show in search results. Search engines still follow its links. |
| `noindex,nofollow` | The page does not show, and its links are not followed. |

Example: a rule with Route Pattern `thank-you*`, Priority `20` and Robots Template `noindex,follow`.

A rule cannot remove a `noindex` that the page already has.

### OG Type Template

Tells social apps, such as Facebook and LinkedIn, what kind of page a shared link is. It does not change the search ranking.

| Text | Use for |
|---|---|
| `website` | Home page, category pages and normal pages |
| `article` | Blog posts and news |
| `product` | Product pages |

### Image Template

The picture that shows when someone shares the page in WhatsApp, LinkedIn or Facebook. It does not change the pictures on the page. Use a public file.

The picture of the product, else the company logo:

```
{{ item.image or site.organization.logo }}
```

The picture of the category:

```
{{ category.image }}
```

One fixed picture for all pages of the rule:

```
/files/end-mill-banner.jpg
```

### Image Alt Template

A short text that describes a picture, for people who cannot see it and for image search. It is used only for a picture that has no other text: see **Image alt text** below.

```
{% if item.search_phrases %}{{ item.search_phrases[0] }}: {% endif %}{{ page.h1 }}
```

Result: `carbide end mills:` and then the heading of the page.

### Twitter Card

The shape of the preview when the link is shared on X (Twitter).

| Value | Preview |
|---|---|
| empty | Large when **Image Template** gives a picture. If not, no change. |
| `summary` | Small square picture beside the text |
| `summary_large_image` | Wide picture above the text. Use it for blog posts. |

### Schema Templates

A table. Each row adds one block of **structured data**: facts in the page code that a search engine reads without a guess, such as the price and stock of a product. Search engines can then show these facts in a result. They do not promise to.

You only pick names here. The content of each block is in **Schema Template**: see its **Help** button.

| Schema Template | What it tells the search engine | Add it to rules for |
|---|---|---|
| `Product` | One product with its price and stock | Website Item |
| `Product Group` | A template product and its sizes | Website Item |
| `Collection Page` | A list of products | Item Group |
| `Blog Posting` | An article, its author and date | Blog Post |
| `About Page` | A page about the company | route `about` |
| `Contact Page` | A page with contact details | route `contact*` |
| `Local Business` | An office or works address and its hours | route `contact*` |

**More than one row.** Add one row for each block. The order of the rows does not matter.

Example 1, rule `Product pages`: two rows.

| Row | Schema Template |
|---|---|
| 1 | `Product Group` |
| 2 | `Product` |

Each product page gets only the block that fits it. A template product gets `Product Group`. A variant or a single product gets `Product`. So one rule serves both.

Example 2, rule `Contact pages`: two rows.

| Row | Schema Template |
|---|---|
| 1 | `Contact Page` |
| 2 | `Local Business` |

The page gets both. `Local Business` gives one block for each address in **SEO Settings** > Company Addresses.

Example 3, one template in more than one rule: make a rule `HSS product pages` for `hss/*` and add `Product Group` and `Product` again. Without these rows, the HSS products lose their price and stock data, because a page uses one rule only.

- Only a template with **Applies To** = **Page Type** can be a row. The save refuses others.
- Do not look for the company, website and breadcrumb blocks. Each page gets them without a row.
- To test, open the page, view its source and search for `application/ld+json`.

## Which rule a page uses

A rule matches a page when each condition that you set is true.

| Field | Condition |
|---|---|
| Reference DocType | The page is a document of this DocType, for example `Web Page` or `Website Item`. |
| Route Pattern | The route matches, for example `blog/*`. `*` is any text, also `/`. Do not start with `/`. |

A page uses one rule: the matching rule with the highest **Priority**. At the same priority, a rule with both conditions wins, then the first name.

## Which value wins

The last one in this list wins.

1. SEO Settings (title, description and site name only).
2. The SEO Rule.
3. The fields **Meta Title**, **Meta Description** and **Meta Image** of the page document. They replace a rule or settings value.
4. **Website Route Meta** for the route.

An empty field, or a template with an empty result, changes nothing.

## Templates

Each template is text with Jinja, for example `{{ page.h1 }} | {{ site.brand }}`. Plain text is also correct. The variables are the same as in a Schema Template: `site`, `page`, `doc`, `item` (product pages: `name`, `code`, `category`, `image`, `description`, `is_template`, `search_phrases`) and `category` (category pages: `name`, `description`, `image`, `search_phrases`). **Site Name** in SEO Settings is also Jinja text. Use `page.h1` for the title of the page without the website title prefix.

| Field | Tags |
|---|---|
| Title Template | `<title>`, `og:title`, `twitter:title` |
| Description Template | `description`, `og:description`, `twitter:description` |
| Canonical Template | the canonical link and `og:url`. A route becomes a full URL. |
| Robots Template | `robots`. It cannot remove a `noindex` that the page already has. |
| OG Type Template | `og:type` |
| Image Template | `og:image`, `twitter:image` |
| Twitter Card | `twitter:card` |

**Schema Templates:** the JSON-LD templates (Applies To = **Page Type**) that the pages of this rule output.

If a template has an error, the page keeps the value before it. The **Error Log** has the rule name and the route.

## Length limits

The title limit is 60 characters and the description limit is 160. You can change both in SEO Settings.

- A longer description is cut at a word.
- A longer title is not cut.
- The save of a rule shows a warning for a longer text. Set **Sample Route** to check a template that has variables.

## Default rules

The system creates these rules one time after `migrate`. The button **Create Missing Records** in **SEO Settings** creates the ones that do not exist. A rule that exists is never changed.

| Rule | Reference DocType | Title | Schema Template |
|---|---|---|---|
| `Product pages` | Website Item | See **Product titles** | `Product Group`, `Product` |
| `Item Group pages` | Item Group | the Item Group, the search phrase if it fits, and the brand | `Collection Page` |
| `Web Pages` | Web Page | the H1 and the brand | none |
| `Blog posts` | Blog Post | the H1 | `Blog Posting` |
| `About page` | route `about` | no change | `About Page` |
| `Contact pages` | route `contact*` | no change | `Contact Page` |

The rules for a DocType have Priority `10`. The route rules `About page` and `Contact pages` have `20`. The **Site Name** of SEO Settings becomes `{{ site.brand }}` if it is empty. To change a text, open the rule. To stop a rule, clear **Enabled**.

## Product titles

The name of a variant has all its dimensions, for example `FØ:4.5 FL:24 SØ:6 OAL:62`, so it is much longer than 60 characters. The title of the rule `Product pages` leaves the dimensions out. The H1 and the page keep the full name.

```
{% set name = item.name if item.is_template else item.category ~ ' ' ~ item.code %}{% set full = name ~ ' | ' ~ site.brand %}{{ full if full | length <= 60 else name }}
```

| Page | Title |
|---|---|
| Variant `CR01GDR016S5` | `Solid Carbide Stub Drills 0X CR01GDR016S5` (no brand, because it does not fit) |
| Variant with a short category, `HR2XGSE00FD3` | `HSS Flat End Mills HR2XGSE00FD3` |
| Template product | `M2-HSS Flat End Mills-BSW \| Rohit Cutting Tools` |

- `item.is_template` is true on a template product page.
- The brand is added only when the whole title has at most 60 characters.
- A template product whose name is longer than 60 characters keeps its full name, so that two pages do not get the same title. To shorten one, add the key `title` to a **Website Route Meta** of its route.

A rule that exists is never changed by the system. To get this title on a site that has the old rule, paste the text above into **Title Template** of `Product pages`.

## Search phrases

A search phrase is a group of words that a buyer types, for example `carbide end mills`. Set it one time in the field **Search Phrase** of an **Item Group** or a **Website Item**.

A page collects each phrase, the most specific first, and drops a duplicate:

1. Its own Website Item.
2. The template Website Item of a variant.
3. Its Item Group.
4. Each parent Item Group.

| Where the page shows them | What it uses |
|---|---|
| Description | The phrases that fit in 160 characters. If none fits, the first one, and the end of the text is cut. |
| A sentence below the product details or the product list | All phrases. Change the sentence in **SEO Settings** > Search Phrase Line. |
| Alt text of an image that has no other source | The first phrase and the H1. |
| Title of a category page | The first phrase, only when the title has at most 60 characters. |

The variables are `item.search_phrases` and `category.search_phrases`, each a list. The filter `fit_phrases(room)` joins the phrases that fit in `room` characters.

Phrases do not use the `keywords` meta tag, because search engines do not rank by it. A page with its own **Meta Description** or **Website Route Meta** keeps that description.

### Templates on a site that has the rules already

A migrate does not change a rule that exists. Paste these texts into the rules.

`Product pages`, **Description Template**:

```
{% set tail = item.name ~ ' from ' ~ site.brand ~ '.' %}{% set lead = item.search_phrases | fit_phrases(158 - tail | length) or item.search_phrases | first | default('') %}{% if lead %}{{ lead[:1] | upper ~ lead[1:] }}: {{ tail }}{% else %}Buy {{ item.name }} from {{ site.brand }}. Category: {{ item.category }}.{% endif %}
```

`Product pages`, **Image Alt Template**:

```
{% if item.search_phrases %}{{ item.search_phrases[0] }}: {% endif %}{{ page.h1 }}
```

`Item Group pages`, **Title Template**:

```
{% set base = category.name ~ ' | ' ~ site.brand %}{% set full = category.name ~ ' | ' ~ (category.search_phrases | first | default('')) ~ ' | ' ~ site.brand %}{{ full if category.search_phrases and full | length <= 60 else base }}
```

`Item Group pages`, **Description Template**:

```
{% set tail = (category.description | replace('><', '> <') | striptags) or (category.name ~ ' from ' ~ site.brand ~ '.') %}{% set lead = category.search_phrases | fit_phrases(158 - tail | length) or category.search_phrases | first | default('') %}{% if lead %}{{ lead[:1] | upper ~ lead[1:] }}: {{ tail }}{% else %}{{ tail }}{% endif %}
```

`Item Group pages`, **Image Alt Template**:

```
{% if category.search_phrases %}{{ category.search_phrases[0] }}: {% endif %}{{ page.h1 }}
```

### Set the phrases and check

1. Open an **Item Group**, for example **Carbide Flat End Mills**.
2. Set **Search Phrase** to `carbide end mills`, and save.
3. Open one product page below that group on the website.
4. The page shows the sentence `Part of our range of carbide end mills.`
5. View the page source and find `<meta name="description">`. The text starts with the phrase.

### Good and bad habits

| Topic | Good | Bad |
|---|---|---|
| Phrase | `carbide end mills` | `carbide end mills, best end mill, end mill price, buy end mill` |
| Levels | Parent: `solid carbide cutting tools`. Child: `carbide end mills`. | The same phrase again on each child |
| Truth | A phrase that describes each product below | `HSS end mills` on a carbide group, or a competitor brand |
| Words | Words that a buyer types | Internal codes such as `CR01 series` |
| Length | 2 to 5 words | A full sentence |
| Category description | Real text on materials, sizes and uses | One paragraph copied to all categories |
| Visibility | Text that the visitor can read | Hidden text, or white text on white |

## A rule for a group of routes

To give all HSS product pages another title, make a rule with Reference DocType `Website Item`, Route Pattern `hss/*`, Priority `20` and Title Template `{{ item.name if item.is_template else item.code ~ ' - ' ~ item.category }}`. Then copy the other fields and the **Schema Templates** rows from `Product pages`, because a page uses one rule only.

## One page only

Use **Website Route Meta**. Its name is the route, for example `news`. Add rows with the keys `title` and `description`. These rows win over each rule.

## Check the result

Open the page on the website and view its source. Check `<title>`, `<meta name="description">` and the canonical link. After a change, reload the page. If it does not change, save **Website Settings**, or run `bench --site <site> clear-website-cache`.

## Image alt text

Every image on a page gets an alt text. The first source found wins:

1. The alt text set in that place: the HTML `alt` attribute, the **Website Image Alt** of a Website Item, or the slide **Heading**.
2. The newest comment on the **File** that starts with `Alt:`, for example `Alt: 4 flute carbide end mill`.
3. The file name, if it has two or more words.
4. The **Image Alt Template** of the SEO Rule. Empty: the H1 of the page.

To set an alt text for an image everywhere, open its **File** and add the comment.

- The slides of a Web Page **Slideshow** use the same sources. The slide **Heading** also shows on the slide as a caption.
- A new, changed or deleted `Alt:` comment shows on the next page load. The system clears the website cache and tells you. You do not need to do more.
- The **Image Description** of a Website Item wins over the comment of its image. Empty: the comment is used. A Website Item with a **Slideshow** shows the slide images: the slide **Heading** wins over the comment.
- If a page still shows the old text, save **Website Settings**, or run `bench --site <site> clear-website-cache`.

## Photos of people

A team photo on `/about` and the author photo of a Blog Post use the `Alt:` comment of the File. With no comment, the alt text is the name of the person. The file name is not used.

The small avatars next to a name, on `/blog` and below a post, are decoration: `alt=""`.

## Image check

When you save a Web Page, Blog Post, Website Slideshow, Website Item, Item Group, Website Settings, Contact Us Settings or About Us Settings:

- A **new** image that has only source 4 stops the save.
- An image that the document **had before** only shows a warning with a link to the File.

Only public files of this site are checked. `alt=""` marks a decorative image. A migrate, an import and a system save are never stopped.

Do not rename a file that the website uses: its address changes. Add the `Alt:` comment.

## Headings

Each page has one H1 text. The page shows it as its heading and as the last breadcrumb. The browser tab and the search result show the **title**.

| Value | Change it here |
|---|---|
| H1 | **H1 Template** of the SEO Rule. Empty: the title of the document. |
| Headings of a template page | **SEO Settings** > Specifications Heading and Variants Heading |
| Heading level of a RIGPL block | **Heading Level** in the block. Empty: 2. |

A Web Page that shows no H1 gets one that only screen readers and search engines see. Switch on **Show Title**, or write an H1 in the page, to show it.

The footer headings, the blog author name and the address on `/contact` come from Frappe templates. Their levels do not change.

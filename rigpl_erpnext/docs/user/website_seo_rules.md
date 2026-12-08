# SEO Rules

An **SEO Rule** sets the title, description and other meta tags of one page type. The values for the whole website are in **SEO Settings**: see its **Help** button. A change needs no code deploy.

Only the role **Website Manager** can open them.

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

Each template is text with Jinja, for example `{{ page.h1 }} | {{ site.brand }}`. Plain text is also correct. The variables are the same as in a Schema Template: `site`, `page`, `doc`, `item` (product pages: `name`, `code`, `category`, `image`, `description`) and `category` (category pages: `name`, `description`, `image`). **Site Name** in SEO Settings is also Jinja text. Use `page.h1` for the title of the page without the website title prefix.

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

All have Priority `10`. The **Site Name** of SEO Settings becomes `{{ site.brand }}` if it is empty. To change a text, open the rule. To stop a rule, clear **Enabled**.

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

To give all HSS product pages another title, make a rule with Reference DocType `Website Item`, Route Pattern `hss/*`, Priority `20` and Title Template `{{ item.name if item.is_template else item.code ~ ' - ' ~ item.category }}`.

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

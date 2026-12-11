# Schema Templates

A Schema Template makes one schema.org node, or a list of nodes. The website writes the nodes into the page as JSON-LD. Search engines and AI assistants read it. A change needs no code deploy.

Only the role **Website Manager** can open Schema Templates.

## Which templates a page outputs

Each page outputs the enabled templates with **Applies To** = **Site**. A page also outputs the **Page Type** templates that its **SEO Rule** lists. A **Web Template** template makes its nodes for each visible Web Page block of that Web Template. A **Component** template appears only inside another template. Each page also outputs the **Navigation** and **Breadcrumb** templates.

## Fields

| Field | Use |
|---|---|
| Template Name | The unique name. |
| Schema Type | The schema.org type, for example `Product` or `Offer`. It becomes `@type`. |
| Enabled | Off: no page outputs the node. |
| Merchant Listing | Also check the properties of a Google merchant listing. |
| Applies To | See above. |
| Web Template | Necessary when Applies To is Web Template. |
| Sample Route | The page that the save check renders. Empty: the home page. |
| ID Expression | The `@id` of the node, for example `{{ page.url }}#webpage`. Nodes with the same `@id` become one node. |
| Condition | An empty or false result: no node. |
| Iterate Over | An expression that gives a list. The template makes one node for each element. The expressions read the element as `row`. |
| Properties | One row for each property. |
| Help | Your notes. |

## Property rows

| Value Type | Value |
|---|---|
| Expression | An expression. |
| Constant | The text as it is. |
| Template | The node of the **Linked Template**. |
| Template List | The nodes of the Linked Template, always as a list. |

A row with a false **Condition** gives no property. An empty value gives no property. The number `0` stays.

Tick **Required** when the save must fail if the property has no value on the Sample Route.

## Expressions

There are two forms:

- One expression, with or without `{{ }}`: `doc.title` or `{{ doc.title }}`. The result keeps its type: a number stays a number and a list stays a list.
- Text with expressions: `{{ page.url }}#webpage`. The result is text.

## Values that you can read

| Name | Content |
|---|---|
| `site.url`, `site.name` | The site address and the app name of Website Settings. |
| `site.brand` | The title prefix of Website Settings, else the company name. |
| `site.organization` | `legal_name`, `email`, `telephone`, `founding_date`, `logo`, `photos` (the photos of the primary location), `same_as` and `address` (`street`, `city`, `state`, `pincode`, `country_code`). See **Where the company data comes from**. |
| `page.route`, `page.url`, `page.title`, `page.h1`, `page.parents` | The page. `page.title` has the title prefix of Website Settings, `page.h1` does not. `page.parents` is the breadcrumb list. |
| `page.crumbs` | The items of the visible breadcrumb: `position`, `name`, `url`. It is empty on a page that shows no breadcrumb. |
| `nav.top_bar` | The rows of the top bar that have a link: `position`, `name`, `url`. |
| `doc` | The fields of the page document. It is empty on a page that has no document. For a Website Item or an Item Group, use `item` or `category`, because their field names can change at an ERPNext upgrade. |
| `category` | On a category page: `name`, `description` (can have HTML) and `image`. |
| `row` | The element of Iterate Over. |

### Product values

| Name | Content |
|---|---|
| `item` | The product of a product page: `is_template`, `id`, `url`, `name`, `code`, `image`, `description`, `category`, `properties`, `varies_by`, `parent`, `offer`. Empty on other pages. |
| `variants` | On a template page, one element for each row of the variant table: `id`, `sku`, `url`, `full`, `name`, `size`, `image`, `properties`, `offer`. |
| `common` | On a template page, the specifications that all variants share: `name`, `value`. |
| `post` | On a blog post: `image` (the **Meta Image**, else the first image of the post) and `author` (`name`, `description`, `image` of the **Blogger**). Empty on other pages. |
| `locations` | One element for each company address of SEO Settings: `id`, `city`, `address`, `telephone`, `latitude`, `longitude`, `map_url`, `photos`, `hours`, `area_served`. |
| `listing` | On a category page, the first page of products, else the sub-categories: `position`, `name`, `url`. |

An `offer` has `price`, `currency`, `availability`, `condition`, `url`, `valid_until` and `shipping`. There is no offer when a visitor who is not logged in sees no price.

## Filters

All standard Jinja filters work. There are two more:

- `plain_text` removes HTML and extra spaces: `doc.description | plain_text | truncate(500)`
- `abs_url` makes a full, encoded address: `doc.meta_image | abs_url`

## Errors

A save fails when:

- an expression has a syntax error;
- an enabled template does not have a property that its type needs;
- a **Required** row has no value on the Sample Route.

Other errors on the Sample Route show a warning.

On a live page, an expression with an error removes only its own property. The page still shows. The **Error Log** gets a row with the title `Schema error: <template> <route>`, at most one time each hour for each property and page.

## Preview

Open a saved template and click **Preview**. Type a route. The dialog shows the JSON-LD of this template and its errors. The preview and the save check read the page as a visitor who is not logged in.

## Example: WebPage

| Field | Value |
|---|---|
| Template Name | WebPage |
| Schema Type | WebPage |
| Applies To | Site |
| ID Expression | `{{ page.url }}#webpage` |

| Property | Value Type | Value |
|---|---|---|
| url | Expression | `page.url` |
| name | Expression | `page.h1` |
| dateModified | Expression | `doc.get("modified")` |

## Example: no Product data for an item without a price

The audit shows this fault for an item that has no price:

`Product <address>#product has no offers or review or aggregateRating`

A `Product` has an `offer` only when the item, or its template, has an **Item Price** in the price list of **E Commerce Settings**. Google reports a `Product` without offers, a review or a rating as an invalid item. The same item can have the fault on its own page and on the page of its template.

If you sell the item, add its **Item Price**. No template changes.

To output no `Product` for an item without a price, set the **Condition** of these two templates:

| Template Name | Condition |
|---|---|
| `Product` | `row.offer` |
| `Variant Product` | `row.offer` |

- The page and its meta tags stay. It has no `Product` data.
- A template page keeps its `ProductGroup`, without these variants.
- A variant above the **Variant Limit** has no offer, so the `ProductGroup` does not list it.
- If visitors who are not logged in see no prices, no page has `Product` data.

Do not add a price of 0, a false review or a false rating.

Then open an **SEO Audit Log** of the item and click **Check Again**.

## Default templates

The system creates these templates one time after `migrate`. The button **Create Missing Records** in **SEO Settings** creates the ones that do not exist. A template that exists is never changed: delete it and click the button to get the default again.

Each value reads the database. When you change the source record, the pages change.

| Template | Applies To | Output |
|---|---|---|
| `Company` | Site | `Organization` of the website, with `Company Address`. |
| `WebSite` | Site | `WebSite`, with the publisher `Company Ref`. |
| `WebPage` | Site | `WebPage` with the address and the H1 of the page. |
| `Product Group` | Page Type | `ProductGroup` on a template product page, with one `Product` for each variant. |
| `Product` | Page Type | `Product` on a variant page, with its `Offer`. |
| `Collection Page` | Page Type | `CollectionPage` on an Item Group page. |
| `Blog Posting` | Page Type | `BlogPosting` on a blog post, with the author `Post Author`. |
| `Local Business` | Page Type | `LocalBusiness` for each company address, on the contact pages. |
| `About Page`, `Contact Page` | Page Type | The `WebPage` node of `/about` and of the contact pages gets the type `AboutPage` or `ContactPage`. |
| `Breadcrumbs` | Breadcrumb | `BreadcrumbList` of the visible breadcrumb. The last item has the text that the page shows. |
| `Top Bar` | Navigation | `SiteNavigationElement` for each link of the top bar. |
| `Slideshow Images` | Web Template | `ImageObject` for each slide. |
| `Item Card Group List`, `Item Cards List` | Web Template | `ItemList` of the products of the block. |
| `Latest Blogs List` | Web Template | `ItemList` of `BlogPosting`. |
| `FAQ Page` | Web Template | `FAQPage` of a **RIGPL FAQ** block. It is created disabled: tick **Enabled** to output it. |
| `Homepage Section List` | Web Template | `ItemList` of the cards of the section. No cards: no node. |
| `Social Video` | Web Template | `VideoObject`. It needs **Video Title** and **Video Upload Date** in the block. |
| `Contact Strip` | Web Template | `contactPoint` of the website `Organization`. |
| `Company Address`, `Company Ref`, `Product List Item`, `Blog List Item`, `Block Blog Post`, `Block Blog Author`, `Block Contact Point`, `Breadcrumb Item`, `Location Address`, `Geo`, `Opening Hours`, `FAQ Question`, `FAQ Answer`, `Section Card Item`, `Post Author`, `Return Policy`, `Product Brand`, `Property Value`, `Product Offer`, `Variant Product`, `Parent Product Group`, `Shipping Details`, `Shipping Region`, `Shipping Charge`, `Delivery Time`, `Handling Time`, `Transit Time`, `Category Listing`, `Listing Item` | Component | Parts of the templates above. |

On `/contact`, the Frappe page shows its own title in the breadcrumb. The last item of `BreadcrumbList` has the title of the browser tab.

A block template is created only if the site has its Web Template.

The rule **Home page** is created for the home page of **Website Settings**. The **Meta Title** and **Meta Description** of the Web Page replace the values of the rule.

To see the property rows of a template, open it. Click **Preview** and type the route of a page to see the result.

## Where the company data comes from

| Value | Change it here |
|---|---|
| Company | **SEO Settings** > Company. Empty: the default company of Global Defaults. |
| Legal name, email, phone, founding date | **Company** |
| Address | **SEO Settings** > Company Addresses: the primary one. Empty: the primary company address of the Company. |
| Brand | **Website Settings** > Title Prefix |
| Logo | **Website Settings** > Banner Image. A private file is not used. |
| Photos | Public image files of the **Address**, named `photo_<address name>_<N>.jpg`. See **Location photos** in the SEO Settings help. The company uses the photos of the primary address, else the logo. |
| Social profiles | **Website Settings** > footer items under the label `Social`. WhatsApp links are not used. |

The email and phone of the Company are public on the website.

## After an update of the app

The default templates are created only when they do not exist. A new version of the app does not change a template that exists on the site. When a release adds a property to a default template, open the template in the desk and add the row by hand. The release notes of the issue name the row.

Rows added after the first version:

| Template | Property | Value | Why |
|---|---|---|---|
| `Return Policy` | `returnPolicyCountry` | `row.country` | Semrush and Google need it. Keep `applicableCountry` too. |
| `Local Business` | `image` | `row.photos or site.organization.logo` | Google asks for an image of a local business. |
| `Local Business` | `hasMap` | `row.map_url` | The map link of the location. |
| `Company` | `image` | `site.organization.photos or site.organization.logo` | Google asks for an image of the organization. |

After you edit a template, clear the cache: `bench --site <site> clear-cache` and `clear-website-cache`.

## Switch on the Page Type templates

A **Page Type** template shows on a page only when the **SEO Rule** of the page lists it in **Schema Templates**. The default rules do this. A Page Type template with the **ID Expression** `{{ page.url }}#webpage` changes the type of the `WebPage` node.

## Check the result

1. Open the template and click **Preview**. Type a route.
2. Open the page on the website and view its source. Search for `application/ld+json`.

## Settings

The values of the company, locations, offers, returns and AI assistants are explained in the **Help** button of **SEO Settings**.

Every page has the same `@id` and `sameAs` for the company. A page that has a document also has `dateModified`.

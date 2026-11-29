# Sitemap and Search Engines

The website lists its pages for search engines at `/sitemap.xml`.

## What the sitemap lists

| Pages | Listed when | Date |
|---|---|---|
| Web Page, Blog Post, Blog Category, Website Item | Published | Last change of the record |
| Item Group (category page) | **Show in Website** is on | Last change of the Item Group |
| `about`, `contact` | Always | Last change of **About Us Settings** or **Contact Us Settings** |
| `all-products`, `shop-by-category` | Always | Last change of a published Website Item or a shown Item Group |

Other fixed pages have no date. Carrier Tracking pages are not listed.

## Remove a page from the sitemap

Set the page to `noindex`. Search engines then do not show it, and the sitemap does not list it.

- One page: open **Website Route Meta**, create a record with the route as its name, and add the key `robots` with the value `noindex`.
- All pages of one type: set **Robots Template** of the **SEO Rule** to `noindex`.

A **Website Route Meta** row wins over the SEO Rule.

A Robots Template that has Jinja reads each record when a search engine asks for the sitemap. This makes the sitemap slow for a type with many pages. Use plain text when possible.

## Robots.txt

A save of **SEO Settings** writes the line `Sitemap:` with the sitemap address into **Website Settings** > Robots.txt, between `# BEGIN RIGPL SEO` and `# END RIGPL SEO`. If you wrote your own `Sitemap:` line outside these markers, only your line stays.

Save **SEO Settings** on the public website, so that the address is the public address.

## Verify the website for Google and Bing

1. In **Google Search Console**, add the website and select the **HTML tag** method. Copy the `meta` tag.
2. In **Bing Webmaster Tools**, add the website and select the **HTML Meta Tag** method. Copy the `meta` tag.
3. Open **Website Settings** and find **<head> HTML**.
4. Add the two tags on new lines. Do not remove the other code in this field.
5. Save, then click **Verify** in each tool.

## Submit the sitemap

1. In each tool, open **Sitemaps**.
2. Enter the address of `/sitemap.xml` and submit it.

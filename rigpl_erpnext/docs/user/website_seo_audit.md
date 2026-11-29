# SEO Audit

The audit opens each page of the sitemap as a visitor who is not logged in, and lists the faults. Open the report **SEO Audit**.

## Run the audit

- The system runs the audit each Saturday at 01:00.
- The button **Run Audit Now** in the report starts it at once. It needs write permission on **SEO Settings**.
- The audit runs in the background. About 3,000 pages take more than some minutes. Refresh the report to see the progress.
- Each run replaces the results of the run before it. **SEO Audit Log** has one record for each page.

## Faults and how to correct them

| Fault Type | Meaning | Correct it in |
|---|---|---|
| Page Status | The page does not open. | The document of the page. See the **Error Log**. |
| Title | No title, or longer than the title limit (60). | **Meta Title** of the document, or the SEO Rule |
| Description | No description, or longer than the limit (160). | **Meta Description** of the document, or the SEO Rule |
| H1 | The page does not have one H1. | The content of the page, or **Heading Level** of its blocks |
| Heading Order | A heading level is skipped, for example H4 after H2. | The content of the page or the description |
| Image Alt | An image has no alt text. | A File comment that starts with `Alt:`. See the SEO Rules guide. |
| JSON-LD | The markup does not parse. | Tell the developer. |
| Missing Property | A schema.org node does not have a required property. | The Schema Template, or the data that it reads |
| Canonical | The canonical address is not the route of the page. | The SEO Rule or the Website Route Meta |
| Noindex | The sitemap lists a page that search engines must not index. | The robots value of the page |
| Breadcrumb | The last breadcrumb is not the same as the H1. | The H1 Template of the SEO Rule |

## Filters

**Fault Type** shows one kind of fault. **Page Type** shows the pages of one document type.

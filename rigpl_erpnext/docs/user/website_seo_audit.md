# SEO Audit

The audit opens each page of the sitemap as a visitor who is not logged in, and lists the faults. Open the report **SEO Audit**.

## Run the audit

- The system runs the audit each Saturday at 01:00.
- The button **Run Audit Now** in the report starts it at once. It needs write permission on **SEO Settings**.
- The audit runs in the background. About 3,000 pages take more than some minutes. Refresh the report to see the progress.
- Each run replaces the results of the run before it. **SEO Audit Log** has one record for each page that has a fault.

## Check one page again

1. Correct the fault.
2. Open the **SEO Audit Log** of the page and click **Check Again**.
3. The log shows the faults that remain. If there is no fault, the log is deleted.

**Open Page** shows the page in a new tab. The check needs write permission on **SEO Settings**.

## Faults and how to correct them

| Fault Type | Meaning | Correct it in |
|---|---|---|
| Page Status | The page does not open. | The document of the page. See the **Error Log**. |
| Title | No title, or longer than the title limit (60). | **Meta Title** of the document, or the SEO Rule |
| Description | No description, or longer than the limit (160). | **Meta Description** of the document, or the SEO Rule |
| H1 | The page does not have one H1. | The content of the page, or **Heading Level** of its blocks |
| Heading Order | A heading level is skipped, for example H4 after H2. The footer is not checked. | The content of the page or the description |
| Image Alt | An image has no alt text. | A File comment that starts with `Alt:`. See the SEO Rules guide. |
| JSON-LD | The markup does not parse. | Tell the developer. |
| Missing Property | A schema.org node does not have a required property. | The Schema Template, or the data that it reads |
| Canonical | The canonical address is not the route of the page. | The SEO Rule or the Website Route Meta |
| Noindex | The sitemap lists a page that search engines must not index. | The robots value of the page |
| Breadcrumb | The last breadcrumb is not the same as the H1. | The H1 Template of the SEO Rule |

## Filters

**Fault Type** shows one kind of fault. **Page Type** shows the pages of one document type.

## Errors of Semrush and Google

The audit above checks the pages of the site. Semrush and the Google Rich Results Test check the markup with their own rules. Use this table to find the correction. An error that stops a rich result comes first. A warning that says optional comes last.

| Message | Meaning | Correct it in |
|---|---|---|
| `A value for the returnPolicyCountry field is required` | The `MerchantReturnPolicy` has no `returnPolicyCountry`. | The `Return Policy` Schema Template: a row `returnPolicyCountry` with `row.country`. Keep `applicableCountry`. |
| `Missing field 'image' (optional)` on a local business | The markup has no photo. | Attach `photo_<address name>_<N>.jpg` to the Address. See **Location photos** in the SEO Settings help. |
| A required property is missing in some other node | A template reads an empty value. | **Preview** the template with the route of the page. The error names the property. |

Check the result in the Rich Results Test (search.google.com/test/rich-results) with the address of the page, then run the campaign of Semrush again. A new crawl can take a day to show the correction.

## What to check after each release

1. Open **SEO Settings** and click **Help** to read what changed.
2. Open the template of the release and add the rows of **After an update of the app** in the Schema Template help.
3. Click **Preview** for `/`, `/contact` and one product page. There must be no error.
4. Run the audit and open the faults of the types **JSON-LD** and **Missing Property** first.

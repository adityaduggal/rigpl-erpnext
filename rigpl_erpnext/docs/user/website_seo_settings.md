# SEO Settings

**SEO Settings** holds the values for the whole website: the company, the locations, the product offers, the return policy and the rules for AI assistants. A change needs no code deploy.

Only the role **Website Manager** can open it.

The button **Setup Guide** shows the first setup with filled examples.

Two other guides explain the rest: the **Help** button of an **SEO Rule** (meta tags of one page type) and of a **Schema Template** (JSON-LD markup).

## First setup

1. Click **Create Missing Records**.
2. Select your locations in **Company Addresses**.
3. Attach a working hours file to each of those addresses.
4. Fill **Products and Offers** and **Return Policy**.
5. Choose the settings of **AI Assistants**.
6. Save, then open your website pages and check them.

## Create Missing Records

The button creates the default **Schema Templates** and **SEO Rules** that do not exist. It also fills an empty **Site Name**, **Specifications Heading**, **Variants Heading** and **llms.txt Body**.

It never changes a record or a value that exists. To get a default again, delete the record or clear the field, then click the button.

## Meta tags

| Setting | Use | Empty |
|---|---|---|
| Site Name | Text of the `og:site_name` tag, for example `{{ site.brand }}`. | No change. |
| Title Template | Title of a page that no SEO Rule gives a title. | No change. |
| Description Template | Description of a page that no SEO Rule gives a description. | No change. |
| Title Limit | The save of an SEO Rule warns above this number of characters. The title is not cut. | 60 |
| Description Limit | A longer description is cut at a word. | 160 |

The templates are text with Jinja. See the **Help** button of an SEO Rule.

## Organization

| Setting | Use | Empty |
|---|---|---|
| Company | The company of the website. | The default company of Global Defaults. |
| Company Addresses | The locations of the company. Only an enabled company address can be selected. The primary one is the address of the company. | The primary company address. The website shows no location. |
| Social Footer Group | The footer links of **Website Settings** under this label are the social profiles. WhatsApp links are not used. | `Social` |

Other company values come from these places:

| Value | Change it here |
|---|---|
| Legal name, email, phone, founding date | **Company** |
| Brand | **Website Settings** > Title Prefix |
| Logo | **Website Settings** > Banner Image. A private file is not used. |

The company email and phone are public on the website.

## Locations

The pages `/contact` and `/contact-us` tell search engines about each address in **Company Addresses**.

| Value | Change it here |
|---|---|
| Postal address and phone | **Address**. The first phone number is used. |
| Coordinates | **Address** > Latitude and Longitude |
| Opening hours | The working hours file of the Address |
| Weekly off day and holidays | **Company** > Default Holiday List |
| Area served | The row `area_served` of the working hours file. Empty: the country of the address. |

### Correct wrong coordinates

The coordinates come from Google and you cannot type them. A saved Google answer is used again. To get new coordinates:

1. Open the Address and correct the address lines, city and pincode.
2. Tick **Dont Update from Google** and save.
3. Clear **Dont Update from Google** and save.
4. Check **Latitude** and **Longitude**.

A save of SEO Settings, or of a selected address, warns when an address has no coordinates. The warning does not find wrong coordinates, so check them.

### Holidays

The **Weekly Off** day of the Holiday List is closed every week. The other holidays of the next 90 days are shown as closed days. All locations use the same list.

Add the holidays to the list. Before the list ends, create the list of the next year and set it on the Company.

## Working hours file

Each location needs a CSV file for its opening hours.

### Make the file

1. Open a spreadsheet and type these columns: `day`, `opens`, `closes`.
2. Add one row for each day. Use the English day name.
3. Write the times in 24 hour form, `HH:MM`, for example `09:00` and `17:30`.
4. Save the file as CSV with the name `working_hours_<address name>.csv`.

The address name is the name at the top of the Address form. For the address `BGH-653`, the file name is `working_hours_BGH-653.csv`.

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

### Attach the file

1. Open the **Address**.
2. Click **Attach File** in the side bar and select the CSV file. A private file works.
3. Open the contact page of the website and check the result.

### Rules

- A day with no times, or with no row, is closed.
- The weekly off day of the Holiday List is always closed.
- `closes` must be later than `opens`. Write each day one time.
- The row `area_served` is optional. Separate the areas with `;`.
- An upload with a wrong row stops. The message gives the row number.
- To change the hours, attach a new file. The newest file is used. Remove the old one to avoid confusion.
- With no file, the location has no opening hours.

## Location photos

A location can have photos. They show as the `image` of the location, and the photos of the primary location are also the `image` of the company.

1. Open the **Address** of the location.
2. Click **Attach File** and select the image. The file must be public. Use `jpg`, `jpeg`, `png` or `webp`.
3. Name the file `photo_<address name>_<N>.jpg`. N is a number from 1 to 99. The photos show in the order of N.

For the address `BGH-653`, the first photo is `photo_BGH-653_1.jpg` and the second is `photo_BGH-653_2.jpg`.

- Write the `_` before N. Without it, `BGH-65` and `BGH-653` can mix their photos.
- An upload with a wrong name, or a private file, stops. The message gives the rule.
- With no photo, a location and the company use the logo.
- A Schema Template reads the photos as `row.photos` (a location) and `site.organization.photos` (the primary location).

Some spreadsheet programs change `09:00` to another form. Open the saved file in a text editor and check it.

## Products and Offers

| Setting | Use | Empty |
|---|---|---|
| Variant Limit | A template product with more variants than this gives only the address and item code of each variant. | 200 |
| Specifications Heading | Heading above the common specifications of a template product page. | No heading. |
| Variants Heading | Heading above the variant table. | No heading. |
| Search Phrase Line | The sentence with the search phrases on product and category pages, with `{{ phrases }}`. | `Part of our range of {{ phrases }}.` |
| Price Valid Days | A price with no **Valid Upto** date is shown as valid for this number of days from today. | No date. |
| Handling Days (Min and Max) | Days to dispatch an order. | No handling time, if Max is empty. |
| Transit Days (Min and Max) | Days from dispatch to delivery. | No transit time, if Max is empty. |

Other offer values come from these places:

| Value | Change it here |
|---|---|
| Price and currency | **Item Price** of the price list in **E Commerce Settings** |
| Show a price | **E Commerce Settings**: **Show Price** and **Hide Price for Guest** |
| Stock | The website warehouse of the Website Item |
| Delivery countries and charges | Enabled **Shipping Rules** of type Selling that have countries. A rule by weight is not used. |

## Return Policy

| Setting | Use |
|---|---|
| Return Policy | `MerchantReturnFiniteReturnWindow`: returns within a number of days. `MerchantReturnNotPermitted`: no returns. `MerchantReturnUnlimitedWindow`: returns at any time. Empty: no return policy is shown. |
| Return Days | Number of days. Necessary for a finite return window. |
| Return Fees | `FreeReturn`: the company pays. `ReturnFeesCustomerResponsibility`: the customer pays. |
| Return Method | `ReturnByMail`, `ReturnInStore` or `ReturnAtKiosk`. |

The values must be the same as in your published warranty and return page.

## AI Assistants

| Setting | Use |
|---|---|
| Publish llms.txt | On: the website shows `/llms.txt`, a short text about the company for AI assistants. Off: the page does not exist. |
| llms.txt Body | The text, with Jinja. It reads `site`, `categories` (`name`, `url`, `description`) and the latest `posts` (`title`, `url`, `description`). |
| Denied AI Crawlers | Crawlers that must not read the website, one name on each line, for example `GPTBot`. Empty: no crawler is denied by this setting. |

The default text shows the company email, phone and address. Remove the lines that you do not want.

The save writes the crawler rules into **Website Settings** > Robots.txt, between `# BEGIN RIGPL SEO` and `# END RIGPL SEO`. Do not edit those lines. Your other lines stay. The same lines hold the `Sitemap:` address (see **Sitemap Help**).

A crawler that has its own lines follows only those lines. A crawler that is not listed follows the `User-agent: *` rules.

## Check the result

1. Save, then open the website page.
2. View the page source and search for `application/ld+json`.
3. If the page does not change, save **Website Settings**, or run `bench --site <site> clear-website-cache`.
4. Test the public website with the Google **Rich Results Test**.

Errors appear in the **Error Log**. A markup error has the title `Schema error`.

# Website Theme

The look of www.rigpl.com is in Desk. A change needs no code deploy. Website Settings **Website Theme** selects the theme. The site uses `rigpl-v12`.

## Colors

Each color is a **Color** record, for example `rigpl-v12-green` with the value `#8BBF46`. The theme links to these records.

| Theme field | Value in `rigpl-v12` | Where you see it |
|---|---|---|
| Primary Color | `rigpl-v12-green` | Buttons, links under the mouse, the line at the top of the navbar |
| Dark Color | `rigpl-v12-dark-purple` | Navbar, footer, menus |

The primary color is also the `theme-color` meta tag of each page. Phone browsers use it for their address bar. To give one page another color, add the key `theme-color` to its **Website Route Meta**.

## Font and buttons

| Field | Value in `rigpl-v12` |
|---|---|
| Google Font | `Poppins` |
| Font Properties | `wght@300;400;700` |
| Font Size | `16px` |
| Button Rounded Corners | Yes |
| Button Shadows | No |
| Button Gradients | No |

## Table variables

**Custom SCSS** has a section from `// RIGPL tables v5 (#126)` to `// End of RIGPL tables`. The variables at its start set the look of the tables on a template page. `$primary` and `$dark` are the theme colors.

| Variable | Default | What it changes |
|---|---|---|
| `$rigpl-variant-head-bg` | `$dark` | Heading row color |
| `$rigpl-variant-head-color` | `$white` | Heading row text |
| `$rigpl-variant-border-color` | `$border-color` | Table borders |
| `$rigpl-variant-stripe-bg` | `$gray-100` | Color of each second row |
| `$rigpl-variant-row-bg` | `$white` | Color of the other rows |
| `$rigpl-variant-hover-bg` | 12% primary | Row color under the mouse |
| `$rigpl-variant-target-bg` | 25% primary | The row that a link with `#<item code>` opens |
| `$rigpl-variant-sorted-color` | `$primary` | Heading text of the sorted column |
| `$rigpl-variant-code-color` | `$dark` | Item code text |
| `$rigpl-variant-meta-color` | `$gray-600` | Small text, for example the item count |
| `$rigpl-variant-max-height` | `75vh` | Height of the table box before it scrolls inside |
| `$rigpl-variant-card-breakpoint` | `sm` | Width at which rows show as cards (`xs`, `sm`, `md`) |
| `$rigpl-variant-head-min-width` | `4.5rem` | Minimum column width |
| `$rigpl-variant-stock-color` | 25% darker primary | Stock text when the variant is in stock |
| `$rigpl-variant-cart-bg` | `$primary` | Add to Cart button color |
| `$rigpl-variant-cart-color` | `$dark` | Add to Cart button text |
| `$rigpl-variant-enquire-bg` | `$dark` | Enquire button color |
| `$rigpl-variant-enquire-color` | `$white` | Enquire button text |
| `$rigpl-variant-buy-card-bg` | 15% primary | Price bar of a card on a phone |
| `$rigpl-variant-button-min-width` | `7.5rem` | Width of the Add to Cart and Enquire buttons |

## Change the theme

1. Open Website Theme `rigpl-v12`.
2. Change a field, a variable or a rule in **Custom SCSS**.
3. Save. The server compiles the theme. If the SCSS has an error, the save shows it and changes nothing.
4. Open the site in a private browser window and check the change.

The server must compile the theme with Node 14. With a newer Node, the compile fails.

The file `website_data/rigpl_v12_theme.scss` in the app is only the first import. A change to the file does not change a live site.

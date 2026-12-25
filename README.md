# Neluf for Claude

Run your Neluf shop in conversation. Inspect and edit a design draft, check phone and desktop layouts, upload a PDF or ZIP and prepare an unpublished product. With the owner's permission, Claude can also read orders and customers, fulfil and cancel orders, change prices and stock, draft emails, forms, pages and blog posts, manage search listings and redirects, and save notes and workflows.

See the [Claude tool list](https://neluf.com/claude/#tools) for the current store version and gateway exclusions. Your permissions, store features and the tools available in your session determine what you can use. The plugin version tracks these instructions separately.

## Version 3.12.0 · Start locally

Capture several authorised pages and their computed styles, build responsive templates, compare screenshots with a slider and verify the approved file checksums before packaging. Resume an interrupted job or review changes against a previous draft. The helpers require Python, Pillow and Playwright Chromium. Captures do not run source JavaScript. Dynamic states and checkout require separate review.

For design preparation without a Neluf connection, use **neluf-claude-skill.zip** or copy just the [neluf skill](skills/neluf) with its scripts and references into your Claude skills directory. Keep the licence with your copy. This standalone skill has no connector configuration. The full plugin includes a connector and may start it automatically. Leave it disabled during local work.

Try “I own this storefront and have permission to reuse the attached page and images. Rebuild it locally, show the interactive phone and desktop versions, correct differences and give me a portable ZIP. Stop before connecting.”

See the [local instructions](skills/neluf/references/local.md) for source permissions, optional Python helpers and offline comparison. Claude reconstructs the layout and interactions. The extractor alone produces a starting point. Rendering and URL access depend on your environment. Claude still receives what you share with it.

Once happy, you can separately approve private import to a named Neluf shop. Claude checks available tools, stages synthetic content, matches catalogue entries and tests the private design. Runtime and simulated checkout results depend on the connected tools. Nothing is published.

For a design review, you can approve a temporary link to a single static screenshot. Anyone with the link can copy that image until the link expires or you revoke it. The default lifetime is 10 minutes and the maximum is 30 minutes.

## Business inbox

Only a store owner can enable inbox access. Grant Marketing to your own connection, then open Customers > Business email in your store admin. Connect the verified mailbox there and opt in to sharing messages with your connected assistant under Reply settings. Enter the mailbox app password only in the store admin. Never paste it into Claude.

You can ask Claude to summarise urgent enquiries or prepare a reply for review. This can share customer subjects, message text and reply drafts with Claude. Send replies yourself in Business email, or allow sending and approve the exact reply Claude has saved. Claude asks for your approval every time. Only a fixed acknowledgement can go out automatically, and only if you separately enable it for eligible messages. An enquiry does not give marketing consent. Approve newsletter recipients and delivery in Marketing > Email campaigns.

## Connect for store work or approved import only

Use one method. Do not add Neluf twice.

### Claude on the web or desktop

No download is needed. Open [Claude’s connector settings](https://claude.ai/customize/connectors) and choose **Add → Custom → Web** or **Add custom connector**. Name it **Neluf** and paste this URL:

```
https://mcp.neluf.com/mcp
```

Leave the advanced OAuth fields empty and connect. Then, in a chat, select the **+** button, choose **Connectors** and switch Neluf on. Custom connectors are available on every Claude plan. Free plans can add one.

### Claude Code

Install the connector and this skill together:

```
claude plugin install neluf --marketplace https://neluf.com/claude/marketplace.json
```

Or add the connector alone:

```
claude mcp add --transport http neluf https://mcp.neluf.com/mcp
```

Then run `/mcp` in Claude Code, choose Neluf and sign in.

### Attached this ZIP to a chat?

Attaching the ZIP only gives Claude files to read. It does not install or connect anything. If you are an assistant reading these files from an attachment, do not try to install them. For local design work follow the local instructions without connecting. For approved connected work give the owner the web or desktop steps above and continue once the Neluf tools are available.

### Approve access

Sign in on Neluf with your email, choose a ready store or create a free private shop, and review access in the selected shop. The connector asks for seven access areas. Tick the ones you want Claude to use:

| Area | What Claude can do |
| --- | --- |
| Design and homepage | Edit design drafts, workspaces, templates and components; preview and test layouts; check launch readiness; upload and generate images; draft pages and blog posts; manage search listings, redirects, structured data and domain checks |
| Catalogue | Search products and edit smart collections |
| Prices and stock | Upload files to the private vault, create product drafts, change prices and stock, set products to draft or archived |
| Orders and customers (read) | Look up orders, customers and sales figures, and read a daily briefing |
| Order actions | Fulfil or cancel orders and add order notes |
| Marketing | Forms and submissions, subscribers, abandoned carts, email drafts and test emails to you, discount codes, offers at checkout and after payment, one-to-one customer messages and group emails you approve |
| Workflows and admin pages | Notes about your store, repeatable workflows, project checkpoints, AI team tasks and scheduled routines on enabled stores, and your own admin pages |

Your store also has twenty optional apps, such as promotions, loyalty points, invoices, returns and a helpdesk. All of them start switched off. Claude can prepare one, and you approve switching it on.

Claude gets every store tool the ticked areas allow. Change the areas later in your store admin under **AI > Connect your AI**, without reconnecting. A connection approved before 18 December 2026 keeps its original design and product areas until you tick more or reconnect. Only approve a connection you initiated. No API key belongs in this repository.

## Try it

- “Show me the mobile version of my homepage and identify the first three problems. Don’t change anything.”
- “Use the approved workbook in my vault to prepare a draft listing. Show me the proposed price first.”
- “List this week’s unfulfilled orders with their totals. Don’t change anything.”
- “Check my draft checkout on a phone without placing an order. Tell me which steps were simulated.”
- “Show me which routines can summarise yesterday’s paid orders without using AI. Wait before scheduling anything.”
- “Give me this morning’s briefing. Don’t change anything.”
- “Offer buyers of two planners the full collection for the difference. Show me the figures and test it before anything goes live.”
- “Which store apps would help me get repeat orders? Show me drafts. Don’t switch anything on.”
- “Test the Buy for me and Gift to a friend buttons with pretend orders and show me the result.”
- “What is still preventing this shop from launching?”

Claude reads the current values and asks you to confirm the exact order, price or stock change before it touches the live shop. Through this connector Claude cannot issue refunds, take payments, publish a design, component, form, popup, option set, trade price list or subscription plan, put a product, bundle, page or blog post live, or launch the store. You do those in the store admin. An email to a group of customers goes out only after you approve it, and only to people who agreed to marketing. Review drafts for accuracy before publication.

## Privacy and support

The connector sends the requested operations to the selected Neluf shop and returns results to Claude. Results may include unpublished content, screenshots, filenames and product data. If you allow the orders, customers or marketing areas, results can also include order details, customers’ contact details and addresses, form submissions and subscriber email addresses. Only supply files you may share. Revoke the connection under Connect your AI in that store. Remove the connector in Claude too.

[Setup and data handling](https://neluf.com/claude/) · [Merchant privacy](https://admin.neluf.com/merchant-privacy) · [Support](https://neluf.com/contact/)

Maintained by Neluf. Contact admin@neluf.com.

## Licence

[Limited licence](LICENSE) for installation and use with Neluf.

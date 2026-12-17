# Neluf for Claude

Prepare a private digital shop in conversation. Inspect an existing design, edit its draft, check phone and desktop layouts, upload a PDF and prepare an unpublished product.

## Connect

Install this plugin through a compatible Claude client. The included HTTP connector uses https://mcp.neluf.com/mcp. Alternatively, add that URL as a custom connector with OAuth in Claude. Do not add it twice.

Sign in on Neluf with your email, choose a ready store or create a free private shop, and review access in the selected shop. Design access includes preview and launch checks. Product access includes the private PDF vault and draft product creation. Only approve a connection you initiated. No API key belongs in this repository.

## Try it

- “Show me the mobile version of my homepage and identify the first three problems. Don’t change anything.”
- “Use the approved workbook in my vault to prepare a draft listing. Show me the proposed price first.”
- “What is still preventing this shop from launching?”

The owner reviews sensitive actions in Neluf. The connector cannot publish a store, activate a product, issue a refund, move money or generate AI media. The underlying store may require additional permissions. Review drafts for accuracy before publication.

## Privacy and support

The connector sends the requested operations to the selected Neluf shop and returns results to Claude. Results may include unpublished content, screenshots, filenames and product data. Only supply files you may share. Revoke the connection under Connect my AI in that store. Remove the connector in Claude too.

[Setup and data handling](https://neluf.com/claude/) · [Merchant privacy](https://admin.neluf.com/merchant-privacy) · [Support](https://neluf.com/contact/)

Maintained by Neluf. Contact admin@neluf.com.

## Licence

[Limited licence](LICENSE) for installation and use with Neluf.

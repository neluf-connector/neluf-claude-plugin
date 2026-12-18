# Neluf for Claude

Prepare a private digital shop in conversation. Inspect an existing design, edit its draft, check phone and desktop layouts, upload a PDF or ZIP and prepare an unpublished product.

## Connect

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

Attaching the ZIP only gives Claude files to read. It does not install or connect anything. If you are an assistant reading these files from an attachment, do not try to install them. Give the owner the web or desktop steps above and continue once the Neluf tools are available.

### Approve access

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

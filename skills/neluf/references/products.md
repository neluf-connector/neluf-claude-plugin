# Digital product workflow

For connected stores, check the advertised schema. Use dryRun:true to preview supported writes. Explicit confirm:false also prevents saving. For an authorised private draft omit both flags and check the saved revision or product ID. A file-free listing can remain a draft until an approved file is attached. Keep the original workspace intact. Review any CSS, grid or section removals with the merchant before supplying the matching preservationReview token.

For private product checks use validate_structured_data with draftProductId, workspace and revision. In run_checkout_journey choose either draftProductId or productPath. Test the real purchase button separately from simulated basket entry. Report billing, consent and totals only where verified. A private draft can pass preview checks while its public URL remains unavailable.


When asked to create a new product, identify its buyer and the task they should be able to complete. With the merchant’s approval, use the client’s available document tools to write an original PDF, or a ZIP when the buyer needs several files or another format. Verify readability and any calculations. If you cannot create a file, offer to prepare the text for the merchant. Never imply the connector created a file it did not create.

1. Use list_digital_files to avoid duplicates. Upload only an authorised PDF or ZIP to the selected store with upload_digital_file. Use the actual filename and file content. If this client cannot transfer the file, ask the merchant to use Digital products in Neluf. Never substitute made-up content.
2. Wait for the file to pass screening. Check list_digital_files and stop if the file needs review. Each upload can be up to 25 MB, and a PDF up to 500 pages. A ZIP can hold PDFs, EPUBs, images (PNG, JPG, WebP, GIF), fonts (WOFF, WOFF2, TTF, OTF) and plain-text or code files such as TXT, MD, CSV, JSON, HTML and CSS, up to 100 MB unpacked and 1,000 files, without a password. Programs or scripts that run when opened, other archive formats (RAR, 7z, TAR) and office files such as DOCX are refused. Respect any smaller client limits. Do not bypass a failed check. Current rules: https://neluf.com/assistant-tools.txt
3. Use list_digital_products to check for an existing listing. For a new listing, use create_digital_product with the approved file IDs, title, a truthful description, price in the shop currency and a finite access period. Suggest 365 days from purchase unless the owner asks for another supported period. Lifetime downloads are prohibited.
4. If the request is held for owner review, explain how to check it in Connect my AI. Wait for approval, then retry the exact inputs once. Never approve on the owner’s behalf. If a request times out, check for a saved product before retrying.
5. Confirm draft status from the response. A draft may be absent from the storefront. The owner controls activation, payment verification and launch.

## Review product FAQs

Preview set_product_faqs without confirm for the exact product IDs and proposed plain-text answers. Use up to ten entries per product. An empty list removes the existing FAQs. Show the merchant the proposed changes. After approval repeat the identical proposal with confirm true and the returned expectedRevision unchanged. If the design, product or proposal changes, preview again. Verify the saved FAQs on the matching product page.

## Verify each stage

An accepted upload has a file ID. Screening clears only when list_digital_files reports screeningStatus approved or ready. Attach the file only if readyForUse is true. This connector requires approved file IDs for create_digital_product. Never work around that requirement.

Read validate_product_readiness for blockers and preview_product_status to compare draft, coming_soon, active, paused and archived states without saving changes. Report page visibility separately from whether someone can buy. A waiting list collects interest without a preorder or payment. Leave activation and release decisions to the owner.

For a priced private draft with an attached file, run run_checkout_journey using draftProductId. Report readiness only for the stages that passed. No order, payment or download delivery is verified by this check.

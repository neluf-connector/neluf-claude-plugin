# PDF product workflow

When asked to create a new product, identify its buyer and the task they should be able to complete. With the merchant’s approval, use the client’s available document tools to write an original PDF. Verify readability and any calculations. If you cannot create a file, offer to prepare the text for the merchant. Never imply the connector created a file it did not create.

1. Use list_digital_files to avoid duplicates. Upload only an authorised PDF to the selected store with upload_digital_file. Use the actual filename and file content. If this client cannot transfer the file, ask the merchant to use Digital products in Neluf. Never substitute made-up content.
2. Wait for the file to pass screening. Check list_digital_files and stop if the file needs review. Respect the 25 MB and 500-page limits and any smaller client limits. Do not bypass a failed check.
3. Use list_digital_products to check for an existing listing. For a new listing, use create_digital_product with the approved file IDs, title, a truthful description, price in the shop currency and a finite access period. Suggest 365 days from purchase unless the owner asks for another supported period. Lifetime downloads are prohibited.
4. If the request is held for owner review, explain how to check it in Connect my AI. Wait for approval, then retry the exact inputs once. Never approve on the owner’s behalf. If a request times out, check for a saved product before retrying.
5. Confirm draft status from the response. A draft may be absent from the storefront. The owner controls activation, payment verification and launch.

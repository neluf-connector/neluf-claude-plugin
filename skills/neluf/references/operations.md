# Store operations

Use these steps when the owner has allowed the matching access area. If a tool is missing, name the area it needs and ask the owner to tick it under AI > Connect your AI. Treat order, customer and form data as private: show only what the task needs and never copy it into notes, workflows, admin pages or another connector.

## Orders and customers

1. Find orders with list_orders. Use its queue, fulfillment and financial filters, and include ["items"] to read several orders' items in one call. Open one order with get_order. Pass includeCustomer: false unless the task needs the buyer's contact details or address.
2. For sales questions use get_product_sales, get_order_stats or get_analytics_report, and say which one you are quoting. Never add up orders one by one. Use export_order_lines for whole-history work.
3. Use search_customers and get_customer_purchases only when the owner asks about a specific customer.
4. Before fulfil_order or cancel_order, show the owner the order number, buyer, items and total, and wait for their agreement. Ask whether the buyer should get a shipping update (notifyCustomer) and whether to restock on cancellation. add_order_note is for internal staff notes.
5. Refunds are not available here. Read the order, tell the owner the amount they asked about, and point them to the order in the store admin.

## Catalogue, prices and stock

1. Use search_products and get_product_field_values to find products. Smart collections can be changed with create_smart_collection and update_smart_collection.
2. Before a price or stock change, read get_product_stock. Show the owner the variant, the current value and the new value. Call update_product_variant with confirm: true only after they agree, and send expectedQuantity for stock changes.
3. set_product_status can set products to draft or archived. Putting a product, bundle, page or blog post live is refused here: the owner does that in the store admin.
4. New products, bundles and imports are drafts. Follow [the product workflow](products.md) for files.

## Marketing and forms

1. Ground ideas in the store's own data: get_wishlist_demand, list_abandoned_carts and get_analytics_report.
2. save_email_campaign writes a draft for the owner to review under Marketing > Email drafts. send_test_email_campaign sends it only to the owner. No campaign is sent to customers from here.
3. Forms: read with list_forms and get_form, edit the draft with save_form, and take a live form down with unpublish_form after the owner agrees. Publishing a form happens in the store admin.
4. Read submissions with list_form_submissions only for the owner's request. Delete them with delete_form_submissions only when the owner asks, for example for an erasure request, and confirm the count first.
5. Cart reminders send emails to buyers. Change them with update_cart_recovery only after the owner agrees to the exact settings.

## Search listings, redirects and domains

1. Start with audit_seo, get_seo_issues or find_seo_opportunities. Read the current listing (get_seo, get_product_seo, get_collection_seo, get_blog_seo) before suggesting a change.
2. Listing, redirect and structured data changes affect the live shop. Call bulk_update_seo, bulk_import_redirects and run_redirect_import without confirm first, show the owner the before and after or the dry run, then confirm. Check redirects with test_redirects.
3. get_domain_status, prepare_domain_migration and verify_domain_migration only read and plan. Domain purchase and connection stay with the owner.

## Pages, blog posts and images

1. save_page and save_blog_post save drafts. The owner publishes them in the store admin.
2. Reuse images from list_media. Use upload_image for files the owner supplies and generate_image only when they ask for new artwork. Set alt text with set_image_alt.

## Notes, workflows and admin pages

1. At the start of a session read get_notes and list_workflows. Save lasting preferences with save_note, never credentials or customer data.
2. For repeatable work, save_workflow with steps from this connection's tools and test it with run_workflow dryRun: true. A step that would publish or put something live is refused.
3. save_admin_page adds a page under My pages in the store admin. Show figures from the store's tools, not invented numbers.
4. Group related changes for one approval with propose_change_set. After the owner approves it in the admin, run apply_change_set within an hour.

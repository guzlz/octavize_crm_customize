{
    'name': 'Boat Accessories Customizations',
    'version': '19.0.2.0.0',
    'summary': 'Custom workflow: SO → Invoice → MO → Delivery',
    'author': 'Octavize',
    'license': 'LGPL-3',
    'category': 'Manufacturing',
    'depends': [
        'octavize_crm_boat',
        'sale_mrp',
        'sale_stock',
    ],
    'data': [
        'security/ir.model.access.csv',
        #'views/sale_order_views.xml',
        'wizard/change_bom_item_views.xml',
        'wizard/change_bom_operation_views.xml',
        'wizard/change_bom_consumed_operation_views.xml',
        'wizard/change_bom_batch_views.xml',
    ],
    'auto_install': False,
    'application': False,
}

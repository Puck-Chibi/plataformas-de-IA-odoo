def post_init_hook(env):
    if env.ref('ai_whatsapp.user_whatsapp_bot', raise_if_not_found=False):
        return
    partner = env['res.partner'].with_context(ai_no_analyze=True).create({
        'name': 'AI WhatsApp Bot',
        'email': 'ai-whatsapp-bot@localhost',
    })
    bot = env['res.users'].with_context(no_reset_password=True).create({
        'login': 'ai_whatsapp_bot',
        'name': 'AI WhatsApp Bot',
        'email': 'ai-whatsapp-bot@localhost',
        'partner_id': partner.id,
        'company_id': env.ref('base.main_company').id,
        'group_ids': [
            (4, env.ref('ai_core.group_ai_user').id),
            (4, env.ref('base.group_user').id),
        ],
    })
    env['ir.model.data'].create({
        'module': 'ai_whatsapp',
        'name': 'user_whatsapp_bot',
        'model': 'res.users',
        'res_id': bot.id,
    })

# ruff: noqa
"""Vulture whitelist for dynamic entry points and framework hooks (ADR-006)."""

from typing import Any

from engine import config, contracts, db, safe_http, services
from engine.api import app as api_app
from engine.api import routes_admin, routes_audit, routes_auth, routes_editorial, routes_mcp
from engine.integrations import keyword_chain
from engine.mcp import oauth as mcp_oauth

_: Any = None

# Pydantic contract attributes and validators
_.validate_total = contracts.ScoringWeights.validate_total
_._check_providers = keyword_chain.ChainKeywordProvider.Settings._check_providers
_._adapt_starts_its_own_brief = routes_editorial.DraftImportRequest._adapt_starts_its_own_brief
_.goal = contracts.CampaignConfig.goal
_.cta_intensity_limits = contracts.CampaignConfig.cta_intensity_limits
_.pillars = contracts.CampaignConfig.pillars
_.image_briefs = contracts.CampaignConfig.image_briefs
_.validate_cta_intensity_limits = contracts.CampaignConfig.validate_cta_intensity_limits

_.voice = contracts.BrandProfile.voice
_.positioning = contracts.BrandProfile.positioning
_.capabilities = contracts.BrandProfile.capabilities
_.prohibited_claims = contracts.BrandProfile.prohibited_claims
_.cta_rules = contracts.BrandProfile.cta_rules
_.validate_optional_text = contracts.BrandProfile.validate_optional_text  # type: ignore[misc]
_.validate_non_empty_text = contracts.BrandProfile.validate_non_empty_text  # type: ignore[misc]
_.validate_list_entries = contracts.BrandProfile.validate_list_entries  # type: ignore[misc]

_.headline = contracts.ResearchRecord.headline
_.canonical_url = contracts.ResearchRecord.canonical_url
_.published_at = contracts.ResearchRecord.published_at
_.event_date = contracts.ResearchRecord.event_date
_.summary = contracts.ResearchRecord.summary
_.facts = contracts.ResearchRecord.facts
_.entities = contracts.ResearchRecord.entities
_.source_type = contracts.ResearchRecord.source_type
_.verification_status = contracts.ResearchRecord.verification_status

_.evidence = contracts.SubScore.evidence
_.is_estimate = contracts.SubScore.is_estimate

_.title = contracts.Opportunity.title
_.angle = contracts.Opportunity.angle
_.funnel_stage = contracts.Opportunity.funnel_stage
_.confidence = contracts.Opportunity.confidence

_.fact = contracts.RequiredFact.fact

_.brand_profile_id = contracts.EditorialBrief.brand_profile_id
_.brand_version = contracts.EditorialBrief.brand_version
_.topic = contracts.EditorialBrief.topic
_.target_audience = contracts.EditorialBrief.target_audience
_.primary_keyword = contracts.EditorialBrief.primary_keyword
_.secondary_keywords = contracts.EditorialBrief.secondary_keywords
_.format = contracts.EditorialBrief.format
_.outline = contracts.EditorialBrief.outline
_.required_facts = contracts.EditorialBrief.required_facts
_.cta_goal = contracts.EditorialBrief.cta_goal

_.text = contracts.DraftClaim.text
_.validate_fact_source = contracts.DraftClaim.validate_fact_source

_.meta_description = contracts.ContentDraft.meta_description
_.body_md = contracts.ContentDraft.body_md
_.faq = contracts.ContentDraft.faq
_.cta = contracts.ContentDraft.cta

_.criterion = contracts.Finding.criterion
_.severity = contracts.Finding.severity
_.detail = contracts.Finding.detail
_.responsible_module = contracts.Finding.responsible_module

_.verdict = contracts.QualityReport.verdict
_.findings = contracts.QualityReport.findings

_.draft_id = contracts.PublishRequest.draft_id
_.destination = contracts.PublishRequest.destination
_.mode = contracts.PublishRequest.mode
_.scheduled_at = contracts.PublishRequest.scheduled_at
_.validate_mode = contracts.PublishRequest.validate_mode

_.external_id = contracts.PublishedContent.external_id
_.status = contracts.PublishedContent.status
_.raw = contracts.PublishedContent.raw
_.validate_status = contracts.PublishedContent.validate_status

_.keyword = contracts.KeywordData.keyword
_.search_volume = contracts.KeywordData.search_volume
_.difficulty = contracts.KeywordData.difficulty
_.cpc_usd = contracts.KeywordData.cpc_usd
_.intent = contracts.KeywordData.intent
_.related_queries = contracts.KeywordData.related_queries
_.cacheable = contracts.KeywordData.cacheable

# Config pack models
_.locales = config.IndustryPack.locales
_.description = config.IndustryPack.description
_.weight = config.RubricCriterion.weight
_.critical = config.RubricCriterion.critical
_.min_words = config.FormatPack.min_words
_.max_words = config.FormatPack.max_words
_.structure = config.FormatPack.structure

from engine.integrations import fakes, ports

# Integrations plugins and ports
_.FakeLLM = fakes.FakeLLM
_.FakeFeedSource = fakes.FakeFeedSource
_.FakeNewsSearch = fakes.FakeNewsSearch
_.FakeExtractor = fakes.FakeExtractor
_.FakeKeywordProvider = fakes.FakeKeywordProvider
_.FakePublisher = fakes.FakePublisher
_.FakeAnalyticsSource = fakes.FakeAnalyticsSource

_.model_name = fakes.FakeLLM.Settings.model_name
_.default_response = fakes.FakeLLM.Settings.default_response
_.default_items_count = fakes.FakeFeedSource.Settings.default_items_count
_.auth_token = fakes.FakeFeedSource.Settings.auth_token
_.default_results_count = fakes.FakeNewsSearch.Settings.default_results_count
_.user_agent = fakes.FakeExtractor.Settings.user_agent
_.default_volume = fakes.FakeKeywordProvider.Settings.default_volume
_.default_cpc = fakes.FakeKeywordProvider.Settings.default_cpc
_.platform_name = fakes.FakePublisher.Settings.platform_name
_.endpoint_url = fakes.FakePublisher.Settings.endpoint_url
_.views_multiplier = fakes.FakeAnalyticsSource.Settings.views_multiplier
_.api_key = fakes.FakeLLM.Settings.api_key
_.model_config = fakes.FakeLLM.Settings.model_config

from engine.integrations import openrouter, trafilatura_extractor

_.OpenRouterLLM = openrouter.OpenRouterLLM
_.default_model = openrouter.OpenRouterLLM.Settings.default_model
_.models_by_stage = openrouter.OpenRouterLLM.Settings.models_by_stage
_.data_policy = openrouter.OpenRouterLLM.Settings.data_policy
_.base_url = openrouter.OpenRouterLLM.Settings.base_url
_.handle_starttag = trafilatura_extractor._MetadataAndLinkParser.handle_starttag

# Mocking and test attributes

from engine import pipeline, services
from engine.strategy import score

_.PIPELINE_STAGES = pipeline.PIPELINE_STAGES
_.process_next_queued_run = pipeline.process_next_queued_run
_.trigger_scheduled_runs = services.trigger_scheduled_runs
_.score_run = services.score_run
_.confidence_level = contracts.Opportunity.confidence_level
_.validate_funnel_stage = contracts.Opportunity.validate_funnel_stage
_.normalize_score = contracts.SubScore.normalize_score
_.report = services.report
_.get_opportunity_report_items = db.get_opportunity_report_items

from tests import test_m18_06_image_api
from tests import (
    conftest,
    test_live_e2e_j0_j4,
    test_m18_06_llm_local,
    test_post_deploy_smoke,
    test_webhooks,
)

_.do_GET = test_post_deploy_smoke._SmokeHandler.do_GET
_.do_POST = test_webhooks.MockWebhookHandler.do_POST
_.log_message = test_webhooks.MockWebhookHandler.log_message
_.pytestmark = test_live_e2e_j0_j4.pytestmark
_.pytest_configure = conftest.pytest_configure  # pytest hook (H2-01)
_.pytest_configure_node = conftest.pytest_configure_node  # pytest-xdist hook (#335)
_._fresh_host_lookups = conftest._fresh_host_lookups  # autouse fixture (#151)
_._network_backend  # httpcore2 pool attribute set by openai_compat (#151)
_._fresh_llm_plugin_cache = conftest._fresh_llm_plugin_cache  # autouse fixture (#162)
_._no_exported_git_repo = conftest._no_exported_git_repo  # autouse fixture
_._dns = test_m18_06_llm_local._dns  # autouse fixture (#134)

# M6-02 HTMLParser hooks and Pydantic contract fields
from engine.audit import page_checks

_.handle_endtag = page_checks._AuditHTMLParser.handle_endtag
_.handle_data = page_checks._AuditHTMLParser.handle_data
_.concurrency = contracts.CrawlConfig.concurrency
_.audited_at = contracts.PageAuditReport.audited_at
_.broken_external_links = contracts.SiteAuditReport.broken_external_links
_.duplicate_meta_descriptions = contracts.SiteAuditReport.duplicate_meta_descriptions
_.crawled_at = contracts.SiteAuditReport.crawled_at

# M7-01 capability entry-point plugins
from engine.capabilities import builtins as cap_builtins

_.CoreComplianceCapability = cap_builtins.CoreComplianceCapability
_.SeoAuditCapability = cap_builtins.SeoAuditCapability
_.EditorialPipelineCapability = cap_builtins.EditorialPipelineCapability
_.RouteMonitorsCapability = cap_builtins.RouteMonitorsCapability
_.TeamCollabCapability = cap_builtins.TeamCollabCapability
_.RemoteMcpCapability = cap_builtins.RemoteMcpCapability

# M14-02 OAuthAuthorizationServerProvider protocol hooks
_.get_client = mcp_oauth.MacyOAuthProvider.get_client
_.authorize = mcp_oauth.MacyOAuthProvider.authorize
_.revoke_token = mcp_oauth.MacyOAuthProvider.revoke_token

# M15-01 FastAPI route handlers
_.create_api_app = api_app.create_api_app
_.old_studio_path  # FastAPI route registered inside create_api_app (M16-03)
_.login = routes_auth.login
_.logout = routes_auth.logout
_.me = routes_auth.me
_.save_locale = routes_auth.save_locale
_.get_capabilities = routes_editorial.get_capabilities
_.get_home = routes_editorial.get_home
_.list_ideas = routes_editorial.list_ideas
_.decide_idea = routes_editorial.decide_idea
_.rerun_run_stage = routes_editorial.rerun_run_stage
_.reject_rest_ideas = routes_editorial.reject_rest_ideas
_.list_drafts = routes_editorial.list_drafts
_.decide_draft = routes_editorial.decide_draft
_.get_draft_studio = routes_editorial.get_draft_studio
_.check_draft = routes_editorial.check_draft
_.verify_draft_claims = routes_editorial.verify_draft_claims
_.preview_ai_action = routes_editorial.preview_ai_action
_.run_ai_action = routes_editorial.run_ai_action
_.get_idea_brief = routes_editorial.get_idea_brief
_.preview_brief_ai_action = routes_editorial.preview_brief_ai_action
_.run_url_audit = routes_audit.run_url_audit
_.run_site_crawl = routes_audit.run_site_crawl
_.list_integrations = routes_admin.list_integrations
_.save_integration = routes_admin.save_integration
_.apply_integration_preset = routes_admin.apply_integration_preset
_.test_integration = routes_admin.test_integration
_.inherit_integrations = routes_admin.inherit_integrations
_.clear_inherited_integrations = routes_admin.clear_inherited_integrations
_.list_webhooks = routes_admin.list_webhooks
_.list_webhook_deliveries = routes_admin.list_webhook_deliveries
_.create_webhook = routes_admin.create_webhook
_.delete_webhook = routes_admin.delete_webhook
_.resend_webhook_delivery = routes_admin.resend_webhook_delivery
_.list_runs = routes_editorial.list_runs
_.start_run = routes_editorial.start_run
_.list_tokens = routes_mcp.list_tokens
_.create_token = routes_mcp.create_token
_.revoke_token = routes_mcp.revoke_token

# Test fixtures (uvicorn.Server.should_exit shutdown flag)
_.should_exit
_.readable  # io.RawIOBase hooks of the dripping test socket (M18-06 S13)
_.readinto

# M10 typed draft schema
_.question = contracts.FAQItem.question
_.answer = contracts.FAQItem.answer
_.button_text = contracts.DraftCTA.button_text
_.intensity = contracts.DraftCTA.intensity
_._coerce_legacy = contracts.FAQItem._coerce_legacy
_._require_uuid_source = contracts.RequiredFact._require_uuid_source
_._normalize_brief_funnel_stage = contracts.EditorialBrief._normalize_brief_funnel_stage
_.providers = routes_auth.providers
_.google_start = routes_auth.google_start
_.google_callback = routes_auth.google_callback
_.inspect_invite = routes_auth.inspect_invite
_.accept_invite = routes_auth.accept_invite
_.setup_status = routes_auth.setup_status
_.setup = routes_auth.setup
_.connect_info = routes_mcp.connect_info
_.list_members = routes_admin.list_members
_.set_capabilities = routes_admin.set_capabilities
_.list_invites = routes_admin.list_invites
_.create_invite = routes_admin.create_invite
_.revoke_invite = routes_admin.revoke_invite
_.set_member_role = routes_admin.set_member_role
_.remove_member = routes_admin.remove_member
_.get_campaign = routes_admin.get_campaign
_.estimate_campaign = routes_admin.estimate_campaign
_.save_campaign = routes_admin.save_campaign
_.get_brand = routes_admin.get_brand
_.export_brand_yaml = routes_admin.export_brand_yaml
_.save_brand = routes_admin.save_brand
_.import_brand_yaml = routes_admin.import_brand_yaml
_.list_sources = routes_admin.list_sources
_.save_source = routes_admin.save_source
_.set_source_enabled = routes_admin.set_source_enabled
_.style_notes = contracts.ImageSlot.style_notes  # S8 export and Studio read it
_.asset_url = contracts.ImageSlot.asset_url  # S8 update_image_slot sets it
_._public_dns = test_m18_06_image_api._public_dns
_.set_image_slot = routes_editorial.set_image_slot
# urllib calls these by name for a redirect
_.http_error_301 = safe_http.SafeRedirectHandler.http_error_301
_.http_error_303 = safe_http.SafeRedirectHandler.http_error_303
_.http_error_307 = safe_http.SafeRedirectHandler.http_error_307
_.http_error_308 = safe_http.SafeRedirectHandler.http_error_308
_._drop_claims = contracts.DraftTextAnswer._drop_claims

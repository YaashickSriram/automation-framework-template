"""
Root conftest.py — Fixture wiring layer

Provides core fixtures: env, app_config, browser_instance, page.
Hooks pytest failure callback for automatic screenshot capture.

Every test receives what it declares — no setup code needed in test files.
"""

import os

import pytest
from playwright.sync_api import sync_playwright

from config.config_loader import ConfigLoader
from utils.logger import get_logger
from utils.screenshot_helper import capture_on_failure

logger = get_logger(__name__)


# ── CLI Options ───────────────────────────────────────────────────────────────
# Note: --headed, --slowmo and --browser-channel are already provided by
# pytest-playwright. Registering them again here crashes pytest at startup.

def pytest_addoption(parser):
    """Register custom CLI flags."""
    parser.addoption(
        "--env",
        action="store",
        default="dev",
        help="Target environment (dev, uat, prod). Loads config/environments/<env>.yaml"
    )


# ── Session-Scope Fixtures ────────────────────────────────────────────────────

@pytest.fixture(scope="session")
def env(request):
    """Returns the environment name passed via --env flag."""
    return request.config.getoption("--env")



@pytest.fixture(scope="session")
def app_config(env):
    """
    Loads and returns the environment configuration dict.
    Resolves ${ENV_VAR} references from .env automatically.
    Stops the run immediately if required values are missing.
    """
    config = ConfigLoader()
    loaded = config.load(env)

    if not loaded.get("base_url"):
        pytest.exit(
            "base_url is empty. Locally: run 'copy .env.example .env'. "
            "In CI: set APP_BASE_URL as a variable on the GitHub environment.",
            returncode=4,
        )

    logger.info(f"Framework initialised — environment: {env.upper()}")
    logger.info(f"Base URL: {loaded.get('base_url')}")
    return loaded


@pytest.fixture(scope="session")
def browser_instance(request, app_config):
    """
    Launches a browser once per session.

    Browser channel is resolved in this order:
      1. --browser-channel CLI flag (from pytest-playwright)
      2. BROWSER_CHANNEL environment variable (set by CI)
      3. browser_channel in the environment YAML
      4. "msedge" (local Windows default)
    Use "chromium" to run Playwright's bundled Chromium — required on
    Linux CI machines and Docker images, where Edge is not installed.
    """
    with sync_playwright() as p:
        headed = request.config.getoption("--headed", default=False)
        slowmo = request.config.getoption("--slowmo", default=0) or 0
        headless = not headed if headed else app_config.get("headless", True)

        channel = (
            request.config.getoption("--browser-channel", default=None)
            or os.getenv("BROWSER_CHANNEL")
            or app_config.get("browser_channel")
            or "msedge"
        )
        launch_args = {"headless": headless, "slow_mo": slowmo}
        if channel != "chromium":
            launch_args["channel"] = channel

        browser = p.chromium.launch(**launch_args)
        logger.info(
            f"Browser launched — channel: {channel} | "
            f"headless: {headless} | slowmo: {slowmo}ms"
        )
        yield browser
        browser.close()
        logger.info("Browser closed")


# ── Function-Scope Fixtures ───────────────────────────────────────────────────

@pytest.fixture(scope="function")
def page(browser_instance, app_config):
    """
    Fresh browser context + page per test.
    Ensures test isolation — no state leaks between tests.
    """
    context = browser_instance.new_context(
        base_url=app_config.get("base_url"),
        viewport={"width": 1920, "height": 1080}
    )
    page = context.new_page()
    yield page
    context.close()


# ── Failure Hook ──────────────────────────────────────────────────────────────

@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """
    Runs after each test phase. Captures screenshot on failure
    and attaches to Allure report automatically.
    """
    outcome = yield
    report = outcome.get_result()

    if report.when == "call" and report.failed:
        page = item.funcargs.get("page")
        if page:
            capture_on_failure(page, item.name)

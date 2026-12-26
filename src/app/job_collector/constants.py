"""Fixed values for job collection: the search keyword, portal names and API URLs."""

# Hardcoded for now; later this will come from the request or the user's profile.
SEARCH_KEYWORD = "Java Developer"

REQUEST_TIMEOUT_SECONDS = 20
RESULTS_PER_PORTAL = 50  # how many jobs to ask each portal for
ARBEITNOW_MAX_PAGES = 3  # Arbeitnow has no keyword search, so we read a few pages and filter

# Portal names, saved as JobCollectorModel.source_portal
REMOTIVE = "remotive"
JOBICY = "jobicy"
ARBEITNOW = "arbeitnow"
JOOBLE = "jooble"
ADZUNA = "adzuna"

# API URLs
REMOTIVE_URL = "https://remotive.com/api/remote-jobs"
JOBICY_URL = "https://jobicy.com/api/v2/remote-jobs"
ARBEITNOW_URL = "https://www.arbeitnow.com/api/job-board-api"
JOOBLE_URL = "https://jooble.org/api/{api_key}"
ADZUNA_URL = "https://api.adzuna.com/v1/api/jobs/{country}/search/1"

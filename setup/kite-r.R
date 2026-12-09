# Install KITE at one commit, and the R packages the kite-mcp cases need.
#
#   Rscript setup/kite-r.R COMMIT
#
# KITE comes from its repository through git, and the other packages from
# CRAN. remotes::install_github would call the GitHub API, and the track
# jobs have no token for it.

args <- commandArgs(trailingOnly = TRUE)
commit <- args[[1]]

repos <- getOption("repos")
if (is.null(repos) || identical(unname(repos["CRAN"]), "@CRAN@")) {
  options(repos = c(CRAN = "https://cloud.r-project.org"))
}

needed <- c("remotes", "data.table", "cli", "jsonlite")
missing <- needed[!vapply(needed, requireNamespace, logical(1), quietly = TRUE)]
if (length(missing) > 0) install.packages(missing)

installed <- tryCatch(utils::packageDescription("KITE")$RemoteSha, error = function(e) NULL)
if (!identical(installed, commit)) {
  remotes::install_git("https://github.com/julianhinz/KITE", ref = commit, git = "external",
                       upgrade = "never")
}

d <- utils::packageDescription("KITE")
cat("KITE", d$Version, d$RemoteSha, "\n")
stopifnot(identical(d$RemoteSha, commit))

class Logit < Formula
  desc "Build standups and retrospective reports from work activity"
  homepage "https://github.com/bhattaraib58/logit"
  url "https://github.com/bhattaraib58/logit.git",
      revision: "3fc4d829c654e65a0a6adf5ea0391011fe8e9898"
  version "2.0.0"
  license "GPL-3.0-only"
  head "https://github.com/bhattaraib58/logit.git", branch: "main"

  depends_on "uv" => :build
  depends_on "git"
  depends_on "python@3.13"

  allow_network_access! :build

  def install
    ENV["UV_PROJECT_ENVIRONMENT"] = libexec.to_s
    ENV["UV_PYTHON_DOWNLOADS"] = "never"
    ENV["UV_LINK_MODE"] = "copy"
    system "uv", "sync", "--locked", "--no-dev", "--no-editable",
           "--python", Formula["python@3.13"].opt_bin/"python3.13"
    bin.install_symlink libexec/"bin/logit"
  end

  test do
    ENV["LOGIT_HOME"] = (testpath/"logit-home").to_s
    ENV["LOGIT_AUTH_BACKEND"] = "env"
    assert_match version.to_s, shell_output("#{bin}/logit --version")
    system bin/"logit", "add", "Checked installation"
    assert_match "Checked installation", shell_output("#{bin}/logit --sources local --format text")
  end
end

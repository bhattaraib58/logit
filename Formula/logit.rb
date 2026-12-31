class Logit < Formula
  desc "Build standups and retrospective reports from work activity"
  homepage "https://github.com/bhattaraib58/logit"
  url "https://github.com/bhattaraib58/logit/releases/download/v2.0.3/logit-2.0.3.tar.gz"
  sha256 "5e0d804934424a901111fb96a211fa7809988fc679e846f521bb9d944d60aeaf"
  version "2.0.3"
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
    assert_match version.to_s, shell_output("#{bin}/logit --version")
  end
end

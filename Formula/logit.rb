class Logit < Formula
  desc "Build standups and retrospective reports from work activity"
  homepage "https://github.com/bhattaraib58/logit"
  url "https://github.com/bhattaraib58/logit/releases/download/v2.0.5/logit-2.0.5.tar.gz"
  sha256 "ab1168e32000eb44e56454326d2de7788d18474665ba79ba90f68a476497c271"
  version "2.0.5"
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

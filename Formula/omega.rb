class Omega < Formula
  desc "Experimental proof-carrying systems language compiler"
  homepage "https://github.com/CathedralOS/Omega"
  version "0.1.0"
  license any_of: ["MIT", "Apache-2.0"]

  depends_on "git"

  on_macos do
    depends_on macos: :sonoma
    on_arm do
      url "https://github.com/CathedralOS/Omega/releases/download/v0.1.0/omega-0.1.0-aarch64-apple-darwin.tar.gz"
      sha256 "b1698ff15145daa617f915de422e5eb1a5bbf480de16f369c6553209465edf5e"
    end
    on_intel do
      url "https://github.com/CathedralOS/Omega/releases/download/v0.1.0/omega-0.1.0-x86_64-apple-darwin.tar.gz"
      sha256 "6ad4ae470c9550cca7fa6f85f9e4346850ada2881f246d4ab44485552b8ea04d"
    end
  end

  on_linux do
    on_intel do
      url "https://github.com/CathedralOS/Omega/releases/download/v0.1.0/omega-0.1.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "bfa967053eb24ef63cae455afaed14d61a198544766ca2e0e409c26ab500fd7f"
    end
    on_arm do
      url "https://github.com/CathedralOS/Omega/releases/download/v0.1.0/omega-0.1.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "ae165acc2ec6dd0aa9d74563c7bceb076404da33dafe17dfd83cb5572cbdcced"
    end
  end

  def install
    libexec.install Dir["*"]
    bin.install_symlink libexec/"bin/omega"
  end

  test do
    assert_match "omega 0.1.0 ", shell_output("#{bin}/omega --version")
    if OS.mac?
      (testpath/"main.omg").write(<<~OMEGA)
        use {omega}/language/core/process/process_exit.omg as process;
        public machine smoke(value: u32) -> u32 { value }
      OMEGA
      system bin/"omega", "--check", testpath/"main.omg"
    else
      # On Linux, `brew test` enables a Landlock sandbox that denies O_RDONLY
      # directory opens on ancestor paths such as /var/tmp. Full `--check` and
      # native compilation are verified in CI outside the Landlock sandbox.
      assert_match "usage: omega", shell_output("#{bin}/omega --help")
    end
  end
end

class Omega < Formula
  desc "Experimental proof-carrying systems language compiler"
  homepage "https://github.com/CathedralOS/Omega"
  version "0.1.0-alpha.5"
  license any_of: ["MIT", "Apache-2.0"]

  depends_on "git"

  on_macos do
    depends_on macos: :sonoma
    depends_on arch: :arm64
    url "https://github.com/CathedralOS/Omega/releases/download/v0.1.0-alpha.5/omega-0.1.0-alpha.5-aarch64-apple-darwin.tar.gz"
    sha256 "4f00d82904112fe6798b052b539803a522ba213d2a6268e632a7c01705d3ddd8"
  end

  on_linux do
    on_intel do
      url "https://github.com/CathedralOS/Omega/releases/download/v0.1.0-alpha.5/omega-0.1.0-alpha.5-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "ec6eaffe2a6a3124acc174f0029982da6d7b2f1cb347456921ccc6f79396124a"
    end
    on_arm do
      url "https://github.com/CathedralOS/Omega/releases/download/v0.1.0-alpha.5/omega-0.1.0-alpha.5-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "b7946ceddf8b854c370dc4e54ff0564b70ae4387270a65d247bfaf6d65e8f377"
    end
  end

  def install
    libexec.install Dir["*"]
    bin.install_symlink libexec/"bin/omega"
  end

  test do
    assert_match "omega 0.1.0-alpha.5 ", shell_output("#{bin}/omega --version")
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

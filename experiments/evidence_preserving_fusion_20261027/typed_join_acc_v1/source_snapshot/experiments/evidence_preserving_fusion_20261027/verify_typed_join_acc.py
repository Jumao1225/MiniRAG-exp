"""Fresh-process, uncached full637 receipt verification. Never sends requests."""
import sys
sys.dont_write_bytecode=True
import typed_join_acc as experiment


if __name__=='__main__':
    experiment.configure(use_cache=False)
    experiment.app.runner.protocol=experiment.app.protocol
    experiment.app.indexed.install_decoder()
    experiment.app.validator.verify(experiment.OUT,methods=experiment.METHODS)

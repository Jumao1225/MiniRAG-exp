"""Fresh-process offline recomputation of all637 paired receipt-bound scores."""
import sys
sys.dont_write_bytecode=True
import run_event_binding_acc as app


if __name__=='__main__':
    app.runner.protocol=app.protocol
    app.indexed.install_decoder()
    app.validator.verify(app.DEFAULT_RUN,methods=app.METHODS)

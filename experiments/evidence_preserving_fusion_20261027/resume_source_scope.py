"""Resume the unchanged source-scope protocol with Windows long-path I/O."""
import sys
sys.dont_write_bytecode = True
import source_scope_acc as trial
import source_scope_io


if __name__ == '__main__':
    source_scope_io.install(trial.app)
    trial.main()

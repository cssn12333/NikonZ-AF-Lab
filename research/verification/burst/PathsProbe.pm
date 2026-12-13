package PathsProbe;
use strict;
use warnings;
END {
    for my $module (sort keys %INC) {
        next unless $module =~ m{^Image/ExifTool(?:\.pm|/)};
        print STDERR join("\t", "TRIAL", $module, $INC{$module}), "\n";
    }
}
1;

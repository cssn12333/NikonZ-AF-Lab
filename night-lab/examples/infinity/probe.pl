#!/usr/bin/env perl
# Read-only diagnostic for Nikon LensData0800. See versions.csv for the stock releases tested.
# perl -Ilib probe.pl              (synthetic tag-table controls only)
# perl -Ilib probe.pl 6885.NEF     (also inspect the hash-verified CC0 sample)
use strict;
use warnings;
BEGIN { $Image::ExifTool::configFile = '' }
use Image::ExifTool;
die "Usage: perl -Ilib probe.pl [6885.NEF]\n" if @ARGV > 1;
my $source = shift;
my $buffer;
if (defined $source) {
    require Digest::SHA;
    open my $fh, '<:raw', $source or die "Cannot open CC0 input\n";
    die "Unexpected length\n" unless -s $fh == 31109991;
    local $/;
    $buffer = <$fh>;
    close $fh;
    die "Unexpected SHA-256\n" unless Digest::SHA::sha256_hex($buffer) eq
        '83c82be0be8865d796096dfbcc8ef2abf5af1bd37db44dfad6715070b0c99d15';
}

# Only the requested public fields are sent to stdout. Missing and zero values stay distinct.
print "version,input,unknown,print_conv,raw,value_conv,print_value,selected,position,steps,width,drive\n";
sub show_result {
    my ($et, $kind, $unknown, $print) = @_;
    my @distance = grep { /^FocusDistance(?: \(\d+\))?$/ } $et->GetFoundTags();
    die "Expected a unique FocusDistance at offset 78\n" unless @distance == 1
        && $et->GetTagID($distance[0]) eq '78';
    my $tag = $distance[0];
    my $selected = $et->GetValue($tag);
    my @values = map { scalar $et->GetValue($tag, $_) } qw(Raw ValueConv PrintConv);
    my @aux = map { scalar $et->GetValue($_, 'ValueConv') // '' }
        qw(LensPositionAbsolute FocusStepsFromInfinity FocusDistanceRangeWidth LensDriveEnd);
    print join(',', $Image::ExifTool::VERSION, $kind, $unknown, $print,
               @values, $selected, @aux), "\n";
}

for my $unknown (0, 1, 2) {
    if (defined $buffer) {
        for my $print (1, 0) {
            my $et = Image::ExifTool->new;
            $et->Options(Unknown => $unknown, PrintConv => $print, Duplicates => 1, Composite => 0);
            $et->ExtractInfo(\$buffer) or die "Extraction failed\n";
            die "Unexpected warning or error\n" if grep { /^(?:Warning|Error)\b/ } $et->GetFoundTags();
            die "Unexpected layout\n" unless $et->GetValue('LensDataVersion') eq '0802';
            show_result($et, '6885', $unknown, $print);
        }
    }
    # Internal API test only. These hypothetical 108-byte blocks are passed straight to
    # the tag table. No photograph, encryption, camera control or file writing is involved.
    my $table = Image::ExifTool::GetTagTable('Image::ExifTool::Nikon::LensData0800');
    for my $steps (0, 1) {
        for my $width (0, 8) {
            my $et = Image::ExifTool->new;
            $et->Options(Unknown => $unknown, PrintConv => 1, Duplicates => 1, Composite => 0);
            $et->{FocusMode} = 'AF-S';
            my $block = '0802' . ("\0" x 104);
            substr($block, 0x30, 2) = pack('v', 1);
            substr($block, 0x4c, 1) = pack('C', $width);
            substr($block, 0x4e, 2) = pack('v', 20480);
            substr($block, 0x58, 1) = pack('C', $steps);
            substr($block, 0x5a, 4) = pack('V', 1234);
            Image::ExifTool::SetByteOrder('II');
            Image::ExifTool::ProcessBinaryData($et, {DataPt => \$block}, $table) or die "Table error\n";
            show_result($et, "table_s$steps" . "_w$width", $unknown, 1);
        }
    }
}

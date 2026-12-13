#!/usr/bin/env perl
# In-memory Nikon 0x0056 sweep. Run with perl -I/path/to/exiftool/lib sweep.pl
use strict;
use warnings;
BEGIN { $Image::ExifTool::configFile = '' }
use Image::ExifTool;

# Synthetic in-memory TIFF, containing a single Nikon type 3 MakerNote.
# Neither raw image bytes nor camera identifiers are needed.
sub artificial_tiff {
    my ($word, $ordinal, $tail) = @_;
    my $header = pack('a2vV', 'II', 42, 8);
    my $block = pack('a4VVV', '0100', $word, $ordinal, $tail);
    my $maker = "Nikon\0\x02\x11\0\0" . $header .
        pack('vvvVVV', 1, 0x0056, 7, length($block), 26, 0) . $block;
    my $make  = "NIKON CORPORATION\0";
    my $model = "NIKON Z5_2\0";
    my $offset = 8 + 2 + 3*12 + 4;
    my $exif = $offset + length($make) + length($model);
    my $pad = $exif % 2 ? "\0" : '';
    $exif += length($pad);
    return $header . pack('v', 3) .
        pack('vvVV', 0x010f, 2, length($make), $offset) .
        pack('vvVV', 0x0110, 2, length($model), $offset+length($make)) .
        pack('vvVV', 0x8769, 4, 1, $exif) .
        pack('V', 0) . $make . $model . $pad .
        pack('vvvVVV', 1, 0x927c, 7, length($maker), $exif+18, 0) . $maker;
}

my @keys = qw(BurstStartSlotNumber BurstStartFolderNumber
              BurstStartImageNumber BurstStartImageType BurstShotNumber);

die "Expected no arguments\n" if @ARGV;
my $et = Image::ExifTool->new;
$et->Options(PrintConv=>0);
$|=1;
print join(',',qw(version slot type_code remainder tested exact missing first_missing last_missing wrong warnings)),"\n";
for my $slot (1,2) {
    for my $type (0,2) {
        my @summary = map { [0,0,0,'','',0,0] } 0..7;
        for my $number (1..9999) {
            my $word = (($slot-1)<<29) | (100<<19) | ($number<<5) | $type;
            my $input = artificial_tiff($word,5,1);
            my $info = $et->ImageInfo(\$input);
            my @got = map { exists $info->{$_} ? $info->{$_} : 'absent' } @keys;
            my $row = $summary[$number%8];
            $row->[0]++;
            if ($info->{Warning} || $info->{Error} || ($info->{FileType}||'') ne 'TIFF') {
                $row->[6]++;
            } elsif (join(',',@got) eq join(',',$slot,100,$number,$type,5)) {
                $row->[1]++;
            } elsif (5 == grep { $_ eq 'absent' } @got) {
                $row->[2]++;
                $row->[3] ||= $number;
                $row->[4] = $number;
            } else {
                $row->[5]++;
            }
            print STDERR "# slot=$slot type=$type completed=$number\n" if $number%2500==0;
        }
        for my $r (0..7) {
            print join(',',$Image::ExifTool::VERSION,$slot,$type,$r,@{$summary[$r]}),"\n";
        }
        for my $tail (0,1) {
            my $empty = artificial_tiff(0,0,$tail);
            my $info = $et->ImageInfo(\$empty);
            die "Empty control parsing error" if $info->{Warning} || $info->{Error} || ($info->{FileType}||'') ne 'TIFF';
            die "Unexpected burst fields in empty control" if grep { exists $info->{$_} } @keys;
        }
    }
}
print STDERR "# PASS 8 empty controls\n";

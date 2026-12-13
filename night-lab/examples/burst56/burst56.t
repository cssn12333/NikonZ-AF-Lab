#!/usr/bin/env perl
# Self-contained read regression. Run with perl -I/path/to/exiftool/lib burst56.t
use strict;
use warnings;
use Test::More;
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
my $et = Image::ExifTool->new;
$et->Options(PrintConv=>0);
diag("Image::ExifTool " . $Image::ExifTool::VERSION);
# Packed constants chosen independently of the generator in burst56.py.
for my $case (
    [ 'empty',       0,          0, 0, [] ],
    [ 'JPG 7',       0x032000e0, 5, 1, [1,100,7,0,5] ],
    [ 'JPG 8',       0x03200100, 5, 1, [1,100,8,0,5] ],
    [ 'JPG 9',       0x03200120, 5, 1, [1,100,9,0,5] ],
    [ 'NEF 8',       0x03200102, 5, 1, [1,100,8,2,5] ],
    [ 'JPG 272',     0x03202200, 1, 0, [1,100,272,0,1] ],
    [ 'JPG 616',     0x03204d00, 5, 1, [1,100,616,0,5] ],
    [ 'JPG 8 card2', 0x23200100, 7, 1, [2,100,8,0,7] ],
    [ 'empty again', 0,          0, 1, [] ],
) {
    my ($name, $word, $ordinal, $tail, $want) = @$case;
    my $blob = artificial_tiff($word,$ordinal,$tail);
    my $info = $et->ImageInfo(\$blob);
    is($info->{Error} || $info->{Warning} || '', '', "$name parses");
    my @got = map { exists $info->{$_} ? 0 + $info->{$_} : () } @keys;
    is_deeply(\@got, $want, "$name, complete numeric burst tuple");
}
done_testing;

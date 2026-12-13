use strict;
use warnings;
BEGIN { $Image::ExifTool::configFile = '' }
use Image::ExifTool;
die "wrong version" unless $Image::ExifTool::VERSION eq shift;
my $et = Image::ExifTool->new;
$et->Options(PrintConv => 0);
my @keys = qw(BurstGroupID BurstStartSlotNumber BurstStartFolderNumber
              BurstStartImageNumber BurstStartImageType BurstShotNumber);
my $ii = pack 'a2vV', 'II', 42, 8;
my $base = $ii . pack('v(vvVV)3V', 3, 271,2,18,50, 272,2,11,68, 34665,4,1,80, 0)
    . "NIKON CORPORATION\0NIKON Z5_2\0\0"
    . pack('vvvVVV', 1, 37500,7,52,98, 0) . "Nikon\0\x02\x11\0\0" . $ii
    . pack('vvvVVV', 1, 86,7,16,26, 0) . '0100';
for my $c (['empty',0,0,0], ['jpg7',0x032000e0,5,1], ['jpg8',0x03200100,5,1],
           ['jpg9',0x03200120,5,1], ['nef8',0x03200102,5,1], ['jpg272',0x03202200,1,0],
           ['jpg616',0x03204d00,5,1], ['jpg8b',0x23200100,7,1], ['empty2',0,0,1],
           ['jpg2048',0x03210000,5,1], ['jpg2055',0x032100e0,5,1]) {
    my ($label,@v) = @$c;
    my $buf = $base . pack('V3', @v);
    my $d = $et->ImageInfo(\$buf);
    die $label if $d->{Error} || $d->{Warning} || $d->{FileType} ne 'TIFF';
    print join("\t", $label, map { defined $d->{$_} ? $d->{$_} : '-' } @keys), "\n";
}
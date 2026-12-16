%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
%                                                                            %
%  FILENAME      : _DotStereo.m                                              %
%  LANGUAGE      : MATLAB                                                    %
%  DESCRIPTION   :                                                           %
%  CREATED ON    : 01:35:15 AM - 12:Dec:2026                                 %
%  CREATED BY    :                                                           %
%  ORGANIZATION  :                                                           %
%  COPYRIGHT     :                                                           %
%  LICENSE       :                                                           %
%  VERSION       :                                                           %
%  LAST SAVED    : 01:35:15 AM - 12:Dec:2026                                 %
%                                                                            %
%  ------------------------------------------------------------------------  %
%  Exported by VFlow from DotStereo.m.vfc | check 34032f694f3bdcf0           %
%  EXPORTED ON   : 01:35:15 AM - 12:Dec:2026                                 %
%  BUILT WITH    : VFlow 2.0.314; Zygote IDE Z 2.19.126.86                   %
%                                                                            %
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
% ;@exportfingerprint sha256 d96c808850432f4601981a3ec27a726195e87f30fec9ce3cf745e18cafef9c97

clear;
% set load('stereoParams.mat');



density = 4;
delay = 2;
mask_thresh = .6;
use_dark = true;
expo = -11;
fname = [ 'dots.png' ] ;
[L, R] = stereoImread(  fname );
s  = size( L);
RimageShift = [ 0, 6 ] ;
R  = imtranslate( R,  RimageShift   );
E = zeros( s(1), s(2) );
L1 = zeros( s(1), 1 );
R1 = zeros( s(1), 1 );
d = zeros( s(1) );
x = zeros( s(1) );
v = 1;
MAXDEPTH = 200;
DEPTHSCALE = 20;
steps = 1;
d = zeros( s(1) );
x = zeros( s(1) );

[ UPhaseL, WPhaseL, UPhaseR, WPhaseR  ] = getPhaseMap( ) ;
fprintf( fname );
thresh = .5;  % set thresh = .1;
bwL = im2bw( L , thresh );
bwR = im2bw( R , thresh );
figure(1);
imshow( [ bwL bwR ] );
drawnow;
tic
[ Xl, Yl, Pl, szl ] = getXYP ( bwL , WPhaseL );  % set [ Xl, Yl, Pl, szl ] = getXYP ( bwL , UPhaseL );
[ Xr, Yr, Pr, szr ] = getXYP ( bwR , WPhaseR );



cla;
P1 = [ Yl , Pl ];
P2 = [ Yr , Pr ];
C  = PointCorr( P1 , P2 );
figure( 2 );
cla;
hold on;
for i=1:length(C)
	X1 = (Xl(C( i,1))) ;  % set
	Y1 = (Yl(C( i,1))) ;
	P1 = (Pl(C( i,1))) ;
	X2 = (Xr(C( i,2))) ;
	Y2 = (Yr(C( i,2))) ;
	P2 = (Pr(C( i,2))) ;
	XX = [ X1 X2 ];
	YY = [ Y1 Y2 ];
	PP = [ P1 P2 ];
	line(XX,YY, PP) ;
	[ z, x ] = Get2DCoord( X1 ,  X2,  s  );
	y = Y1;
	V( i , : ) = [ x, y, z ];
end
pc = pointCloud( V );  % set
pcwrite( pc, 'PC.ply' );

scatter3( Xr,Yr,Pr, 'r' ) ;
scatter3( Xl,Yl,Pl, 'b' ) ;
hold off;
figure(9);  % set
pcshow( pc, 'markersize', 50 );
toc
Rl = 5*ones( szl( 1 ), 1  );  % set
Rr = 5*ones( szr( 1 ), 1  );
figure(1);
imshow( [ L R ] );
hold on;
viscircles( [ Xl  ,  Yl  ], Rl  ,'Color', 'b' );  % set
viscircles( [ Xr + s(2) ,  Yr  ], Rr ,'Color', 'r' );
hold off;
% set figure(2); plot( d ); drawnow;



function [ d, x ] = Get2DCoord( XL,  XR, s )  % computes depth at x given the Left and Right eye corresponing values and s = size( image )
	epsilon = .0000001;  % set
	MAXD = 1500;
	NOMINALD = 0 ;
	ZSCALE = 9;
	T = 50;
	view_angle = pi/3 ;
	F = (view_angle / 2) / (s(2)/2) ;
	cx = s(2)/2;
	ThetaL = pi/2 - atan( (XL-cx) * F );
	ThetaR = pi/2 - atan( (cx-XR) * F );
	d = T * sin(ThetaR) * sin( ThetaL ) / ( sin( ThetaL + ThetaR ) + epsilon );
	d = d*ZSCALE
	if     abs(d) > MAXD
	
		d = NOMINALD;
	end
	% set d = SCALEDEPTH*d;
	x = double( XL ) + 1;
end
function [ CorrArray ] = PointCorr( P1 , P2 )  % input 2 lists of points and output a corrArray of indcies of matched points
	XTOL= 4 ;  % set XTOL= 2;
	YTOL= 0.05 ;

	N1 = length( P1 );
	N2 = length( P2 );
	E = zeros( N1 ,  N2 );





	inx = 1;
	for n1 = 1:N1  % for x = X0:X1
		x1 = P1(n1,1);  % set
		y1 = P1(n1,2);
		for  n2 = 1:N2  % for  y = Y0:Y1
			x2 = P2(n2,1);  % set
			y2 = P2(n2,2);
			if  abs(x2-x1) <= XTOL  && abs(y2-y1) <= YTOL
			
				E( n1, n2 ) = 1 / (y1-y2)^2 ;  % set E( n1, n2 ) = 1 / ((x1-x2)^2 + (y1-y2)^2 + 0.001);
				inx= inx+1;
			end
		end
	end
	k = 1;
	for i=1:N1
		if   nnz( E(i,:)  ) > 0
		
			[t, j] = max( E(i,:) )  % set  ////
			CorrArray( k, : ) = [ i, j ];
			k = k + 1;
		end
	end
end
function [ UL, WL, UR, WR ] = getPhaseMap( )
	[ L1, R1 ] = stereoImread( 'F1.png');  % set / //
	[ L2, R2 ] = stereoImread( 'F2.png');
	[ L3, R3 ] = stereoImread('F3.png');
	dL1 = double(L1);
	dL2 = double(L2);
	dL3 = double(L3);
	dR1 = double(R1);
	dR2 = double(R2);
	dR3 = double(R3);
	WL = atan(sqrt(3) * (dL1 - dL3)./(2*dL2-dL1-dL3) );
	WL(isnan(WL)) = 0;
	UL = unwrap( 'WL' );
	WR = atan(sqrt(3) * (dR1 - dR3)./(2*dR2-dR1-dR3) );
	WR(isnan(WR)) = 0;
	UR = unwrap( 'WR' );
end
function [ X, Y, P, sz ] = getXYP ( BW , Phase )  % computes the image coordinates for a bw dot image and the phases at each point
	stats = regionprops( 'table', BW, 'Centroid' );  % set stats = regionprops('table', BW, 'Centroid', 'MajorAxisLength','MinorAxisLength')

	sz = size(stats)
	centers = stats.Centroid ;
	for i=1:length(centers)
		ix = round( centers(i,2)) ;  % set
		iy = round( centers(i,1)) ;
		fx = centers(i,2) - ix ;
		fy = centers(i,1) - iy ;
		J(i) = Phase( ix , iy );
	end
	P = 'J';  % set
	X = centers( :, 1 );
	Y = centers( :, 2 );
end
function [L,R] = stereoImread( file )  % // //
	% set  //STEREOIMREAD Summary of this function goes here //

	simg = imread( file );
	s = size( simg );
	R = simg(:,1+s(2)/2:s(2));
	L = simg(:,1:s(2)/2);
end  % //// //
% set   Export  Date: 02:13:10 PM - 04:Apr:2019.


% VFlow export 01:35:15 AM - 12:Dec:2026  lines 160  chars 4054  check v1:656b73d5

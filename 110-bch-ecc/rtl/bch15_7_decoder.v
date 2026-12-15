`timescale 1ns/1ps
// BCH(15,7), t=2 hard-decision decoder over GF(16), primitive polynomial x^4+x+1.
// Bit i is the coefficient of x^i. Combinational and synthesizable RTL.
module bch15_7_decoder(
  input  wire [14:0] codeword_in,
  output reg  [14:0] codeword_out,
  output reg  [3:0]  syndrome1,
  output reg  [3:0]  syndrome2,
  output reg  [3:0]  syndrome3,
  output reg  [3:0]  syndrome4,
  output reg  [1:0]  corrected_count,
  output reg         decode_fail
);
  function [3:0] gf_mul;
    input [3:0] a; input [3:0] b;
    reg [4:0] aa; reg [3:0] bb; reg [3:0] p; integer k;
    begin
      aa={1'b0,a}; bb=b; p=0;
      for(k=0;k<4;k=k+1) begin
        if(bb[0]) p=p^aa[3:0];
        bb=bb>>1; aa=aa<<1;
        if(aa[4]) aa=aa^5'h13;
      end
      gf_mul=p;
    end
  endfunction

  function [3:0] gf_pow_alpha;
    input integer exponent;
    integer k; integer e;
    reg [3:0] v;
    begin
      e=exponent%15; if(e<0)e=e+15; v=1;
      for(k=0;k<e;k=k+1) v=gf_mul(v,4'h2);
      gf_pow_alpha=v;
    end
  endfunction

  function [3:0] gf_inv;
    input [3:0] a;
    integer k; reg [3:0] result;
    begin
      result=0;
      for(k=1;k<16;k=k+1) if(gf_mul(a,k[3:0])==4'h1) result=k[3:0];
      gf_inv=result;
    end
  endfunction

  reg [3:0] s1,s2,s3,s4,det,l1,l2,z,eval;
  reg [14:0] fixed_word;
  reg [1:0] roots;
  reg [3:0] check1,check2,check3,check4;
  integer i,j;
  always @* begin
    s1=0;s2=0;s3=0;s4=0;
    for(i=0;i<15;i=i+1) begin
      if(codeword_in[i]) begin
        s1=s1^gf_pow_alpha(i);
        s2=s2^gf_pow_alpha(2*i);
        s3=s3^gf_pow_alpha(3*i);
        s4=s4^gf_pow_alpha(4*i);
      end
    end
    syndrome1=s1;syndrome2=s2;syndrome3=s3;syndrome4=s4;

    // For t=2, Berlekamp-Massey reduces to solving the two-step syndrome
    // recurrence. A zero determinant denotes the one-error (or no-error) case.
    det=gf_mul(s2,s2)^gf_mul(s1,s3);
    l1=0;l2=0;
    if(s1!=0 || s2!=0 || s3!=0 || s4!=0) begin
      if(det==0) begin
        if(s1!=0) l1=s1;
        else if(s2!=0) l1=gf_pow_alpha(1); // fallback is rejected by post-correction syndrome check
      end else begin
        l1=gf_mul(gf_mul(s3,s2)^gf_mul(s1,s4),gf_inv(det));
        l2=gf_mul(gf_mul(s2,s4)^gf_mul(s3,s3),gf_inv(det));
      end
    end

    fixed_word=codeword_in;roots=0;
    for(i=0;i<15;i=i+1) begin
      z=gf_pow_alpha(-i);
      eval=4'h1^gf_mul(l1,z)^gf_mul(l2,gf_mul(z,z));
      if(eval==0) begin fixed_word[i]=~codeword_in[i]; roots=roots+1'b1; end
    end
    corrected_count=roots;
    check1=0;check2=0;check3=0;check4=0;
    for(i=0;i<15;i=i+1) if(fixed_word[i]) begin
      check1=check1^gf_pow_alpha(i);check2=check2^gf_pow_alpha(2*i);
      check3=check3^gf_pow_alpha(3*i);check4=check4^gf_pow_alpha(4*i);
    end
    codeword_out=fixed_word;
    decode_fail=(check1!=0 || check2!=0 || check3!=0 || check4!=0 || roots>2);
  end
endmodule
